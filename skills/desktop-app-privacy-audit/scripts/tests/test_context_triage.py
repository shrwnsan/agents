#!/usr/bin/env python3
"""Offline tests for context-triage.py against a loopback mock of the System One API.

No real API traffic and no real key: a local HTTP server answers POSTs from a
per-test marker table (the first marker found as a substring of the request
state wins; a one-element answer list repeats, a longer list is consumed in
order) and answers GETs with a 404. Run from the skill directory:

    python3 scripts/tests/test_context_triage.py
"""

import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "context-triage.py"
SKILL_DIR = SCRIPT.parent.parent
ROOT_TAIL = os.path.join("agent-skills", "desktop-app-privacy-audit")

ROUTES = {}
ROUTES_LOCK = threading.Lock()
HITS = []  # the state of every POST, in arrival order; guarded by ROUTES_LOCK
PORT = None
SANDBOX_XDG = None  # XDG_DATA_HOME for every run that does not name one


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            body = {}
        state = body.get("state", "")
        answer = None
        with ROUTES_LOCK:
            HITS.append(state)
            for marker, seq in ROUTES.items():
                if marker in state:
                    answer = seq.pop(0) if len(seq) > 1 else seq[0]
                    break
        if answer is None:
            self.send_response(500)  # unregistered marker: loud, not silent
            self.end_headers()
            return
        choice, confidence = answer
        payload = json.dumps({
            "answers": {"classification": {"choice": choice, "confidence": confidence}},
            "model": "mock-jev-0",
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def setUpModule():
    global PORT, SANDBOX_XDG
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    PORT = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    SANDBOX_XDG = tempfile.TemporaryDirectory()


def tearDownModule():
    SANDBOX_XDG.cleanup()


def register(marker, answers):
    with ROUTES_LOCK:
        ROUTES[marker] = list(answers)


def api_calls(marker):
    """How many POSTs so far carried marker in their state."""
    with ROUTES_LOCK:
        return sum(marker in state for state in HITS)


def load_harness():
    """Import context-triage.py as a module, for unit tests of its path
    logic. Bytecode stays off, so the skill directory (often a symlink into
    a repository) gets no __pycache__."""
    spec = importlib.util.spec_from_file_location("context_triage", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    with mock.patch.object(sys, "dont_write_bytecode", True):
        spec.loader.exec_module(mod)
    return mod


def write_jsonl(dirpath, name, rows):
    path = Path(dirpath) / name
    with open(path, "w") as f:
        for row in rows:
            f.write((row if isinstance(row, str) else json.dumps(row)) + "\n")
    return path


def run_triage(*args, cwd=None, drop_key=False, extra_env=None, script=None):
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TYPESAFE_BASE_URL"] = f"http://127.0.0.1:{PORT}/v1/systemone"
    env.pop("TYPESAFE_MODEL", None)
    env.pop("TRIAGE_OUT_DIR", None)  # tests opt in through extra_env
    # A receipt written to the default location goes to a temp data home,
    # whatever XDG_DATA_HOME the caller exported.
    env["XDG_DATA_HOME"] = SANDBOX_XDG.name
    if drop_key:
        env.pop("TYPESAFE_API_KEY", None)
    else:
        env["TYPESAFE_API_KEY"] = "test-key"
    env.update(extra_env or {})
    return subprocess.run(
        [sys.executable, str(script or SCRIPT), *args],
        capture_output=True, text=True, cwd=cwd, env=env, timeout=60,
    )


def receipt_path(proc):
    lines = [l for l in proc.stdout.splitlines() if l.startswith("receipt: ")]
    assert lines, f"no receipt line in stdout: {proc.stdout!r} stderr: {proc.stderr!r}"
    return Path(lines[-1].split(": ", 1)[1])


def receipt_rows(proc):
    return [json.loads(l) for l in receipt_path(proc).read_text().splitlines()]


class TriageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out_env = {"TRIAGE_OUT_DIR": self.tmp.name}

    def xdg(self):
        """A data home base that does not exist yet, and its env entry."""
        base = Path(self.tmp.name) / "xdg"
        return base, {"XDG_DATA_HOME": str(base)}

    def contexts(self, rows, marker, answers, *extra_args, **kwargs):
        register(marker, answers)
        source = write_jsonl(self.tmp.name, "contexts.jsonl", rows)
        return run_triage("contexts", str(source), "--delay", "0",
                          *extra_args, extra_env=self.out_env, **kwargs)


class AccessTests(TriageTest):
    def test_probe_needs_no_key(self):
        proc = run_triage("probe", drop_key=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("reachable status=404", proc.stdout)

    def test_baseline_requires_key(self):
        corpus = write_jsonl(self.tmp.name, "corpus.jsonl",
                             [{"id": "a", "label": "benign-vendored", "context": "M_KEY"}])
        proc = run_triage("baseline", "--corpus", str(corpus), drop_key=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("SKIP_REASON=TYPESAFE_API_KEY", proc.stderr)


class GateTests(TriageTest):
    def test_pipeline_benign_read_escalates(self):
        proc = self.contexts(
            [{"id": "t", "context": "M_PBEN", "pipeline_shaped": True}],
            "M_PBEN", [("benign-vendored", 0.99)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(receipt_rows(proc)[0]["gate"], "escalate")

    def test_pipeline_feature_read_escalates(self):
        proc = self.contexts(
            [{"id": "t", "context": "M_PFEAT", "pipeline_shaped": True}],
            "M_PFEAT", [("feature-wired", 0.99)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(receipt_rows(proc)[0]["gate"], "escalate")

    def test_pipeline_pipeline_read_auto_resolves(self):
        proc = self.contexts(
            [{"id": "t", "context": "M_PPIPE", "pipeline_shaped": True}],
            "M_PPIPE", [("pipeline-indicator", 0.99)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(receipt_rows(proc)[0]["gate"], "auto-resolve")

    def test_unflagged_row_warns_and_auto_resolves(self):
        proc = self.contexts(
            [{"id": "t", "context": "M_UNFLAG"}],
            "M_UNFLAG", [("benign-vendored", 0.99)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("pipeline_shaped", proc.stderr)
        row = receipt_rows(proc)[0]
        self.assertEqual(row["gate"], "auto-resolve")
        self.assertFalse(row["pipeline_shaped"])

    def test_below_threshold_escalates(self):
        proc = self.contexts(
            [{"id": "t", "context": "M_LOWCONF", "pipeline_shaped": False}],
            "M_LOWCONF", [("benign-vendored", 0.60)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(receipt_rows(proc)[0]["gate"], "escalate")

    def test_confirm_band_keeps_lower_confidence(self):
        proc = self.contexts(
            [{"id": "t", "context": "M_BAND", "pipeline_shaped": False}],
            "M_BAND", [("feature-wired", 0.77), ("feature-wired", 0.72)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        row = receipt_rows(proc)[0]
        self.assertEqual(row["confidence"], 0.72)
        self.assertTrue(row["confirm_rerun"])
        self.assertNotIn("confirm_class_flip", row)

    def test_confirm_band_class_flip_escalates(self):
        proc = self.contexts(
            [{"id": "t", "context": "M_FLIP", "pipeline_shaped": False}],
            "M_FLIP", [("feature-wired", 0.77), ("benign-vendored", 0.90)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        row = receipt_rows(proc)[0]
        self.assertEqual(row["predicted"], "feature-wired")  # kept lower confidence
        self.assertEqual(row["gate"], "escalate")
        self.assertTrue(row["confirm_class_flip"])


class ReceiptTests(TriageTest):
    def test_receipt_extensions(self):
        register("M_EXT", [("benign-vendored", 0.99)])
        source = write_jsonl(self.tmp.name, "contexts.jsonl",
                             [{"id": "t", "context": "M_EXT", "pipeline_shaped": False}])
        proc = run_triage("contexts", str(source), "--delay", "0", extra_env=self.out_env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(str(receipt_path(proc)).endswith(".jsonl"))

        corpus = write_jsonl(self.tmp.name, "corpus.jsonl",
                             [{"id": "c", "label": "benign-vendored", "context": "M_EXT",
                               "pipeline_shaped": False}])
        proc = run_triage("baseline", "--corpus", str(corpus), "--delay", "0",
                          "--reps", "1", extra_env=self.out_env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(str(receipt_path(proc)).endswith(".json"))

    def test_out_inside_skill_dir_refused(self):
        register("M_OUTGUARD", [("benign-vendored", 0.99)])
        source = write_jsonl(self.tmp.name, "contexts.jsonl",
                             [{"id": "t", "context": "M_OUTGUARD", "pipeline_shaped": False}])
        target = SKILL_DIR / "evil.jsonl"
        self.addCleanup(lambda: target.unlink(missing_ok=True))
        proc = run_triage("contexts", str(source), "--delay", "0",
                          "--out", str(target), extra_env=self.out_env)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("skill directory", proc.stderr)
        self.assertFalse(target.exists())

    def test_default_receipts_land_in_data_home_not_cwd(self):
        register("M_XDG", [("benign-vendored", 0.99)])
        base, env = self.xdg()  # does not exist yet
        cwd = Path(self.tmp.name) / "cwd"
        cwd.mkdir()
        root = str(base) + os.sep + ROOT_TAIL + os.sep
        source = write_jsonl(self.tmp.name, "contexts.jsonl",
                             [{"id": "t", "context": "M_XDG", "pipeline_shaped": False}])
        proc = run_triage("contexts", str(source), "--delay", "0", cwd=cwd, extra_env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = receipt_path(proc)
        self.assertTrue(str(out).startswith(root + "triage" + os.sep),
                        f"receipt not in the data home: {out}")
        self.assertTrue(str(out).endswith(".jsonl"))
        # XDG: a directory the harness creates is owner-only.
        self.assertEqual(stat.S_IMODE(out.parent.stat().st_mode), 0o700)

        corpus = write_jsonl(self.tmp.name, "corpus.jsonl",
                             [{"id": "c", "label": "benign-vendored", "context": "M_XDG",
                               "pipeline_shaped": False}])
        proc = run_triage("baseline", "--corpus", str(corpus), "--delay", "0",
                          "--reps", "1", cwd=cwd, extra_env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = receipt_path(proc)
        self.assertTrue(str(out).startswith(root + "baseline" + os.sep),
                        f"receipt not in the data home: {out}")
        self.assertTrue(str(out).endswith(".json"))
        self.assertEqual(list(cwd.iterdir()), [])

    def test_default_receipt_ignores_the_callers_xdg_data_home(self):
        # Running the suite must not write into the runner's real data home.
        register("M_SANDBOX", [("benign-vendored", 0.99)])
        inherited = Path(self.tmp.name) / "inherited"
        source = write_jsonl(self.tmp.name, "contexts.jsonl",
                             [{"id": "t", "context": "M_SANDBOX", "pipeline_shaped": False}])
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(inherited)}):
            proc = run_triage("contexts", str(source), "--delay", "0")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(str(receipt_path(proc)).startswith(SANDBOX_XDG.name + os.sep),
                        f"receipt not in the sandbox: {receipt_path(proc)}")
        self.assertFalse(inherited.exists())

    def test_cwd_inside_skill_dir_writes_nothing_in_cwd(self):
        register("M_SKILLCWD", [("benign-vendored", 0.99)])
        base, env = self.xdg()
        source = write_jsonl(self.tmp.name, "contexts.jsonl",
                             [{"id": "t", "context": "M_SKILLCWD", "pipeline_shaped": False}])
        before = set(SCRIPT.parent.iterdir())
        self.addCleanup(lambda: [p.unlink() for p in set(SCRIPT.parent.iterdir()) - before])
        proc = run_triage("contexts", str(source), "--delay", "0",
                          cwd=SCRIPT.parent, extra_env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = receipt_path(proc)
        self.assertTrue(str(out).startswith(str(base) + os.sep),
                        f"receipt not in the data home: {out}")
        self.assertEqual(set(SCRIPT.parent.iterdir()), before)

    def test_triage_out_dir_inside_skill_dir_refused(self):
        register("M_OUTDIRGUARD", [("benign-vendored", 0.99)])
        source = write_jsonl(self.tmp.name, "contexts.jsonl",
                             [{"id": "t", "context": "M_OUTDIRGUARD", "pipeline_shaped": False}])
        before = set(SCRIPT.parent.iterdir())
        proc = run_triage("contexts", str(source), "--delay", "0",
                          extra_env={"TRIAGE_OUT_DIR": str(SCRIPT.parent)})
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("skill directory", proc.stderr)
        self.assertEqual(set(SCRIPT.parent.iterdir()), before)

    def test_symlinked_script_guards_and_finds_corpus(self):
        register("M_SYMLINK", [("benign-vendored", 0.99)])
        base, env = self.xdg()
        source = write_jsonl(self.tmp.name, "contexts.jsonl",
                             [{"id": "t", "context": "M_SYMLINK", "pipeline_shaped": False}])
        link = Path(self.tmp.name) / "context-triage.py"
        link.symlink_to(SCRIPT)
        before = set(SCRIPT.parent.iterdir())
        self.addCleanup(lambda: [p.unlink() for p in set(SCRIPT.parent.iterdir()) - before])

        # Run through the symlink from inside the skill directory: the
        # skill directory is resolved through the link, and the receipt
        # goes to the data home.
        proc = run_triage("contexts", str(source), "--delay", "0",
                          cwd=SCRIPT.parent, script=link, extra_env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = receipt_path(proc)
        self.assertTrue(str(out).startswith(str(base) + os.sep),
                        f"receipt not in the data home via symlinked script: {out}")
        self.assertEqual(set(SCRIPT.parent.iterdir()), before)

        # An --out that reaches the skill directory through a symlink to
        # the directory is refused as well.
        dir_link = Path(self.tmp.name) / "skill-link"
        dir_link.symlink_to(SKILL_DIR, target_is_directory=True)
        target = SKILL_DIR / "evil.jsonl"
        self.addCleanup(lambda: target.unlink(missing_ok=True))
        proc = run_triage("contexts", str(source), "--delay", "0",
                          "--out", str(dir_link / "evil.jsonl"), script=link, extra_env=env)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("skill directory", proc.stderr)
        self.assertFalse(target.exists())

        corpus = write_jsonl(self.tmp.name, "corpus.jsonl",
                             [{"id": "c", "label": "benign-vendored", "context": "M_SYMLINK",
                               "pipeline_shaped": False}])
        # TRIAGE_OUT_DIR is the directory that holds the symlink. It is not
        # the skill directory, so the receipt is written there.
        proc = run_triage("baseline", "--corpus", str(corpus), "--delay", "0",
                          "--reps", "1", script=link, extra_env=self.out_env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(receipt_path(proc).parent, Path(self.tmp.name))


class RefusalTests(TriageTest):
    """A receipt path the harness refuses is refused before the first API
    call, so a refusal never throws away a finished run."""

    def run_mode(self, mode, marker, *args, **kwargs):
        register(marker, [("benign-vendored", 0.99)])
        row = {"id": "a", "context": marker, "pipeline_shaped": False}
        if mode == "baseline":
            corpus = write_jsonl(self.tmp.name, "corpus.jsonl",
                                 [{**row, "label": "benign-vendored"}])
            return run_triage("baseline", "--corpus", str(corpus), "--delay", "0",
                              "--reps", "1", *args, **kwargs)
        source = write_jsonl(self.tmp.name, "contexts.jsonl", [row])
        return run_triage("contexts", str(source), "--delay", "0", *args, **kwargs)

    def assert_refused(self, proc, marker, message):
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(message, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(api_calls(marker), 0, "the run scored before it refused")

    def test_skill_dir_refused(self):
        target = SKILL_DIR / "evil.out"
        self.addCleanup(lambda: target.unlink(missing_ok=True))
        before = set(SKILL_DIR.iterdir())
        for mode in ("baseline", "contexts"):
            for how, args, env in (
                    ("out", ("--out", str(target)), {}),
                    ("out-dir", (), {"TRIAGE_OUT_DIR": str(SKILL_DIR)})):
                with self.subTest(mode=mode, how=how):
                    marker = f"M_REFUSE_SKILL_{mode}_{how}"
                    proc = self.run_mode(mode, marker, *args, extra_env=env)
                    self.assert_refused(proc, marker, "skill directory")
        self.assertEqual(set(SKILL_DIR.iterdir()), before)

    def test_existing_receipt_refused_without_force(self):
        for mode in ("baseline", "contexts"):
            with self.subTest(mode=mode):
                marker = f"M_REFUSE_EXISTS_{mode}"
                target = Path(self.tmp.name) / f"{mode}.out"
                target.write_text("keep")
                proc = self.run_mode(mode, marker, "--out", str(target))
                self.assert_refused(proc, marker, "output exists")
                self.assertEqual(target.read_text(), "keep")

    def test_missing_output_directory_refused(self):
        missing = Path(self.tmp.name) / "absent"
        for mode in ("baseline", "contexts"):
            for how, args, env in (
                    ("out", ("--out", str(missing / "r.out")), {}),
                    ("out-dir", (), {"TRIAGE_OUT_DIR": str(missing)})):
                with self.subTest(mode=mode, how=how):
                    marker = f"M_REFUSE_ABSENT_{mode}_{how}"
                    proc = self.run_mode(mode, marker, *args, extra_env=env)
                    self.assert_refused(proc, marker, "no such output directory")
        self.assertFalse(missing.exists())

    @unittest.skipIf(os.geteuid() == 0, "root ignores directory modes")
    def test_unwritable_output_refused_before_scoring(self):
        # A directory that exists but cannot be written to. baseline used to
        # open its receipt only after scoring, so this lost the whole run.
        locked = Path(self.tmp.name) / "locked"
        locked.mkdir()
        locked.chmod(0o555)
        self.addCleanup(locked.chmod, 0o755)
        for mode in ("baseline", "contexts"):
            with self.subTest(mode=mode):
                marker = f"M_REFUSE_UNWRITABLE_{mode}"
                proc = self.run_mode(mode, marker, "--out", str(locked / "r.out"))
                self.assert_refused(proc, marker, "cannot open receipt for writing")
        self.assertEqual(list(locked.iterdir()), [])

    def test_unresolvable_data_home_refused(self):
        # No absolute home and no absolute XDG_DATA_HOME: the default root
        # would be relative and put the receipt under the working directory.
        cwd = Path(self.tmp.name) / "cwd"
        cwd.mkdir()
        env = {"HOME": "relative", "USERPROFILE": "relative", "XDG_DATA_HOME": ""}
        for mode in ("baseline", "contexts"):
            with self.subTest(mode=mode):
                marker = f"M_REFUSE_HOME_{mode}"
                proc = self.run_mode(mode, marker, cwd=cwd, extra_env=env)
                self.assert_refused(proc, marker, "XDG_DATA_HOME")
                self.assertEqual(list(cwd.iterdir()), [])


class DataHomeTests(unittest.TestCase):
    """data_home(): the XDG data directory on macOS, Linux and WSL, and
    %LOCALAPPDATA% on native Windows."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.harness = load_harness()

    def data_home(self, os_name=None, **env):
        """Call data_home() with a clean environment: the home directory
        plus env. os_name pretends to run on another platform; os.path
        stays the host's, so the tests compare joined components."""
        clean = {"HOME": self.home, "USERPROFILE": self.home, **env}
        if os_name is None:
            with mock.patch.dict(os.environ, clean, clear=True):
                return self.harness.data_home()
        with mock.patch.dict(os.environ, clean, clear=True), \
                mock.patch.object(os, "name", os_name):
            return self.harness.data_home()

    def xdg_default(self):
        return os.path.join(self.home, ".local", "share", *ROOT_TAIL.split(os.sep))

    def test_xdg_default_when_unset(self):
        self.assertEqual(self.data_home(), self.xdg_default())

    def test_empty_xdg_data_home_falls_back_to_default(self):
        self.assertEqual(self.data_home(XDG_DATA_HOME=""), self.xdg_default())

    def test_relative_xdg_data_home_is_ignored(self):
        # A relative root would put receipts back under the working directory.
        self.assertEqual(self.data_home(XDG_DATA_HOME="relative/data"), self.xdg_default())

    def test_xdg_data_home_override(self):
        base = os.path.join(self.home, "elsewhere")
        self.assertEqual(self.data_home(XDG_DATA_HOME=base), os.path.join(base, ROOT_TAIL))

    def test_windows_uses_localappdata(self):
        base = os.path.join(self.home, "Local")
        self.assertEqual(self.data_home("nt", LOCALAPPDATA=base), os.path.join(base, ROOT_TAIL))

    def test_windows_fallback_when_localappdata_unset(self):
        expected = os.path.join(self.home, "AppData", "Local", ROOT_TAIL)
        self.assertEqual(self.data_home("nt"), expected)

    def test_relative_home_is_refused(self):
        # A relative root would put receipts under the working directory.
        with self.assertRaises(SystemExit) as refused:
            self.data_home(HOME="relative", USERPROFILE="relative")
        self.assertIn("XDG_DATA_HOME", str(refused.exception))

    def test_unresolvable_home_is_refused(self):
        # expanduser("~") returns "~" unchanged when HOME is unset and the uid
        # has no passwd entry, as in a container run as an arbitrary user.
        with mock.patch.object(os.path, "expanduser", lambda path: path), \
                self.assertRaises(SystemExit) as refused:
            self.data_home()
        self.assertIn("XDG_DATA_HOME", str(refused.exception))

    def test_windows_without_absolute_home_names_localappdata(self):
        with self.assertRaises(SystemExit) as refused:
            self.data_home("nt", HOME="relative", USERPROFILE="relative")
        self.assertIn("LOCALAPPDATA", str(refused.exception))


class InputValidationTests(TriageTest):
    def test_non_object_row_rejected_before_receipt(self):
        source = write_jsonl(self.tmp.name, "contexts.jsonl", [
            {"id": "ok", "context": "M_NOBJ", "pipeline_shaped": False},
            ["not", "an", "object"],
        ])
        proc = run_triage("contexts", str(source), "--delay", "0", extra_env=self.out_env)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("line 2", proc.stderr)
        self.assertEqual(list(Path(self.tmp.name).glob("triage-contexts-*")), [])

    def test_missing_context_field_rejected(self):
        source = write_jsonl(self.tmp.name, "contexts.jsonl", [{"id": "x"}])
        proc = run_triage("contexts", str(source), "--delay", "0", extra_env=self.out_env)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("'context'", proc.stderr)
        self.assertEqual(list(Path(self.tmp.name).glob("triage-contexts-*")), [])

    def test_reps_zero_rejected(self):
        corpus = write_jsonl(self.tmp.name, "corpus.jsonl",
                             [{"id": "a", "label": "benign-vendored", "context": "M_REPS"}])
        proc = run_triage("baseline", "--corpus", str(corpus), "--reps", "0",
                          "--delay", "0", extra_env=self.out_env)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--reps", proc.stderr)


class CorpusTests(TriageTest):
    def synthetic_positives(self):
        corpus = SKILL_DIR / "assets" / "corpus.jsonl"
        return [row for line in corpus.read_text().splitlines() if line.strip()
                for row in [json.loads(line)]
                if row.get("synthetic") and row.get("label") == "pipeline-indicator"]

    def test_synthetic_pipeline_positives_are_flagged(self):
        rows = self.synthetic_positives()
        self.assertEqual(len(rows), 7)
        for row in rows:
            self.assertIs(row.get("pipeline_shaped"), True, row["id"])

    def test_packaged_positives_gate_every_prediction_class(self):
        rows = self.synthetic_positives()
        self.assertEqual(len(rows), 7)
        corpus = write_jsonl(self.tmp.name, "positives.jsonl", rows)
        for predicted in ("benign-vendored", "feature-wired",
                          "declared-telemetry", "pipeline-indicator"):
            with self.subTest(predicted=predicted):
                for row in rows:
                    register(row["context"], [(predicted, 0.99)])
                out = Path(self.tmp.name) / f"{predicted}.json"
                proc = run_triage("baseline", "--corpus", str(corpus),
                                  "--delay", "0", "--reps", "1", "--out", str(out),
                                  extra_env=self.out_env)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                receipt = json.loads(receipt_path(proc).read_text())
                self.assertEqual(len(receipt["rows"]), 7)
                expected = "auto-resolve" if predicted == "pipeline-indicator" else "escalate"
                for row in receipt["rows"]:
                    self.assertEqual(row.get("gate"), expected, row["id"])
                    self.assertIs(row.get("pipeline_shaped"), True, row["id"])
                self.assertNotIn("lack pipeline_shaped", proc.stderr)


class BaselineTests(TriageTest):
    def test_unflagged_warning_names_every_row(self):
        register("M_ALL", [("pipeline-indicator", 0.9)])
        rows = [{"id": f"p{i}", "label": "pipeline-indicator", "context": f"M_ALL {i}"}
                for i in range(7)]
        corpus = write_jsonl(self.tmp.name, "corpus.jsonl", rows)
        proc = run_triage("baseline", "--corpus", str(corpus), "--delay", "0",
                          "--reps", "1", extra_env=self.out_env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for i in range(7):
            self.assertIn(f"p{i}", proc.stderr)
        self.assertNotIn(" ...", proc.stderr)

    def test_unflagged_pipeline_positive_warns_and_summary_counts(self):
        register("M_BUNFLAG", [("pipeline-indicator", 0.9)])
        register("M_BMISS", [("benign-vendored", 0.9)])
        register("M_BNEG", [("benign-vendored", 0.9)])
        corpus = write_jsonl(self.tmp.name, "corpus.jsonl", [
            {"id": "pos-unflagged", "label": "pipeline-indicator", "context": "M_BUNFLAG"},
            {"id": "pos-flagged", "label": "pipeline-indicator", "context": "M_BMISS",
             "pipeline_shaped": True},
            {"id": "neg", "label": "benign-vendored", "context": "M_BNEG",
             "pipeline_shaped": False},
        ])
        proc = run_triage("baseline", "--corpus", str(corpus), "--delay", "0",
                          "--reps", "1", extra_env=self.out_env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("pos-unflagged", proc.stderr)
        self.assertNotIn("'neg'", proc.stderr)

        receipt = json.loads(receipt_path(proc).read_text())
        summary = receipt["summary"]
        self.assertEqual(summary["pipeline_false_clears"], 1)
        self.assertEqual(summary["pipeline_shaped_missed"], 1)
        rows = {r["id"]: r for r in receipt["rows"]}
        self.assertEqual(rows["pos-flagged"]["gate"], "escalate")
        self.assertEqual(rows["pos-unflagged"]["gate"], "auto-resolve")
        self.assertEqual(rows["pos-unflagged"]["model"], "mock-jev-0")


if __name__ == "__main__":
    unittest.main()
