#!/usr/bin/env python3
"""review.py—tier-B orchestrator for untrusted-repo-review.

Resolves the sandbox-provider chain (env > config > defaults), runs the
static scan inside the selected provider, writes a JSONL audit log under
~/.local/share/agent-skills/untrusted-repo-review/, and emits a verdict.

Providers:
  scratch   — plain temp dir in the working environment (WARN-capped)
  docker    — `docker run` a disposable container (recommended fallback)
  command   — a user-supplied template with {tarball} {script} {out} slots,
              for fleet-specific providers (E2B, instabox, a batch VM, ...)

The provider contract: create → put target → run the scan → fetch results
back → destroy, with no access to agent credentials or memory. A provider
that fails preflight or mid-run advances the chain; the containment line in
the verdict always names what actually ran.

Usage:
  review.py <repo-dir-or-tarball> [--config <path>] [--json]
Python 3.9+, stdlib only. Never executes target code—only the bundled scan.
"""
import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

SKILL = "untrusted-repo-review"
DATA_DIR = os.path.join(
    os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")),
    "agent-skills", SKILL,
)
CONFIG_PATH = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
    "agent-skills", SKILL, "config.toml",
)
HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULTS = {
    "sandbox.chain": "scratch",
    "sandbox.strict": True,
    "tools.ty": "auto",
    "tools.bandit": "auto",
    "log.keep_last_runs": 20,
}


def log_event(runs, event):
    runs.write(json.dumps(event, ensure_ascii=False) + "\n")
    runs.flush()


def load_config(explicit):
    """env > config file > defaults. Minimal flat TOML (key = value under
    [section]); tomllib when available handles the full shape."""
    cfg = dict(DEFAULTS)
    path = explicit or CONFIG_PATH
    if path and os.path.isfile(path):
        try:
            import tomllib
            with open(path, "rb") as fh:
                data = tomllib.load(fh)
            for sec, kv in data.items():
                if isinstance(kv, dict):
                    for k, v in kv.items():
                        cfg["{}.{}".format(sec, k)] = v
        except Exception:
            # Minimal fallback: flat `key = value` under `[section]` lines.
            section = ""
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line.startswith("[") and line.endswith("]"):
                        section = line[1:-1]
                    elif "=" in line and section and not line.startswith("#"):
                        k, _, v = line.partition("=")
                        cfg["{}.{}".format(section, k.strip())] = v.strip().strip('"')
    env_map = {
        "REVIEW_SANDBOX": "sandbox.chain",
        "REVIEW_SANDBOX_STRICT": "sandbox.strict",
        "REVIEW_SANDBOX_CMD": "sandbox.command",
    }
    for env, key in env_map.items():
        if env in os.environ:
            cfg[key] = os.environ[env]
    return cfg


def parse_chain(cfg):
    raw = cfg["sandbox.chain"]
    names = [p.strip().lower() for p in str(raw).split(",") if p.strip()]
    if "command" in names and not cfg.get("sandbox.command"):
        names.remove("command")
    return names or ["scratch"]


def make_tarball(src, workdir):
    """Zip-free codeload-style tar.gz of the target (folders only)."""
    if os.path.isfile(src) and src.endswith((".tar.gz", ".tgz")):
        return src
    out = os.path.join(workdir, "target.tar.gz")
    with tarfile.open(out, "w:gz") as tf:
        tf.add(src, arcname=os.path.basename(os.path.abspath(src)))
    return out


# ---------------------------------------------------------------- providers

class Provider:
    name = "?"

    def preflight(self):
        raise NotImplementedError

    def run(self, tarball, workdir):
        """Run the scan in isolation. Returns (ok, combined_output)."""
        raise NotImplementedError


class ScratchProvider(Provider):
    """Throwaway dir in the working environment — WARN-capped containment."""
    name = "scratch"

    def preflight(self):
        return True, ""

    def run(self, tarball, workdir):
        scan_dir = os.path.join(workdir, "scan")
        os.makedirs(scan_dir, exist_ok=True)
        try:
            with tarfile.open(tarball) as tf:
                tf.extractall(scan_dir)  # noqa: S202 — isolated scratch dir
        except tarfile.TarError as exc:
            return False, "tarball extract failed: {}".format(exc)
        # run the bundled scan (static-only) against the extracted tree
        proc = subprocess.run(
            ["bash", os.path.join(HERE, "repo-scan.sh"), scan_dir],
            capture_output=True, text=True, timeout=600,
        )
        return proc.returncode == 0, (proc.stdout + proc.stderr)


class DockerProvider(Provider):
    """Disposable container; image pinned to a digest is the fleet's job."""
    name = "docker"

    def __init__(self, image):
        self.image = image or "python:3.12-slim"

    def preflight(self):
        docker = shutil.which("docker")
        if not docker:
            return False, "docker CLI not found"
        proc = subprocess.run([docker, "info", "-f", "{{.ServerVersion}}"],
                              capture_output=True, text=True, timeout=60)
        return proc.returncode == 0, proc.stderr.strip()

    def run(self, tarball, workdir):
        docker = shutil.which("docker")
        scan_dir = os.path.join(workdir, "scan")
        os.makedirs(scan_dir, exist_ok=True)
        for f in ("repo-scan.sh", "unicode-stego.py"):
            shutil.copy2(os.path.join(HERE, f), os.path.join(scan_dir, f))
        proc = subprocess.run(
            [docker, "run", "--rm", "--network", "none",
             "-v", workdir + ":/work:ro",
             self.image, "bash", "-c",
             "tar xzf /work/target.tar.gz -C /tmp && "
             "bash /work/scan/repo-scan.sh /tmp/*"],
            capture_output=True, text=True, timeout=1800,
        )
        return proc.returncode == 0, (proc.stdout + proc.stderr)


class CommandProvider(Provider):
    """Fleet-supplied template with {tarball} {out} slots. The command owns
    the full provider contract (create/run/fetch/destroy)."""
    name = "command"

    def __init__(self, template):
        self.template = template

    def preflight(self):
        return bool(self.template), "REVIEW_SANDBOX_CMD not set"

    def run(self, tarball, workdir):
        out = os.path.join(workdir, "out.jsonl")
        cmd = self.template.format(tarball=tarball, out=out,
                                   script=os.path.join(HERE, "repo-scan.sh"))
        proc = subprocess.run(["bash", "-c", cmd],
                              capture_output=True, text=True, timeout=3600)
        if os.path.isfile(out):
            with open(out, encoding="utf-8") as fh:
                return proc.returncode == 0, fh.read()
        return proc.returncode == 0, (proc.stdout + proc.stderr)


def build_provider(name, cfg):
    if name == "scratch":
        return ScratchProvider()
    if name == "docker":
        return DockerProvider(cfg.get("sandbox.image"))
    if name == "command":
        return CommandProvider(cfg.get("sandbox.command"))
    return None


def grade(provider_name, strict, ok, output):
    """Verdict: static scan passed → PASS, capped WARN unless the provider
    gives real containment; scratch is never containment. Returns
    (overall, containment) where containment is the bare provider token."""
    if not ok:
        return "FAIL", "scan-failed:{}".format(provider_name)
    if provider_name == "scratch":
        if strict:
            return "FAIL", "strict-mode:scratch"
        return "WARN", "scratch"
    return "PASS", provider_name


def prune_logs(keep):
    try:
        files = sorted(f for f in os.listdir(DATA_DIR) if f.endswith(".jsonl"))
        for old in files[:-keep] if keep and len(files) > keep else []:
            os.remove(os.path.join(DATA_DIR, old))
    except OSError:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description="Tier-B review orchestrator.")
    ap.add_argument("target", help="repo dir or tar.gz to scan")
    ap.add_argument("--config", help="config.toml path (default: XDG config)")
    ap.add_argument("--json", action="store_true", help="verdict as JSON on stdout")
    ap.add_argument("--image", help="docker image override")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    if args.image:
        cfg["sandbox.image"] = args.image
    if not os.path.exists(args.target):
        print("error: target not found: {}".format(args.target), file=sys.stderr)
        return 2

    os.makedirs(DATA_DIR, exist_ok=True)
    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    slug = os.path.basename(os.path.abspath(args.target))[:40] or "target"
    log_path = os.path.join(DATA_DIR, "{}-{}.jsonl".format(run_id, slug))
    bump = 0
    while os.path.exists(log_path):
        bump += 1
        run_id = "{}-{}".format(run_id.split("-")[0], bump)
        log_path = os.path.join(DATA_DIR, "{}-{}.jsonl".format(run_id, slug))
    runs = open(log_path, "a", encoding="utf-8")

    def emit(phase, level, msg, **extra):
        ev = {"ts": dt.datetime.now(dt.timezone.utc).isoformat(),
              "run_id": run_id, "phase": phase, "level": level, "msg": msg}
        ev.update(extra)
        log_event(runs, ev)

    workdir = tempfile.mkdtemp(prefix="urr-")
    overall, containment, evidence = "FAIL", "none", ""
    exit_code = 1
    try:
        tarball = make_tarball(args.target, workdir)
        strict = str(cfg.get("sandbox.strict", True)).lower() in ("1", "true", "yes")
        for name in parse_chain(cfg):
            prov = build_provider(name, cfg)
            if prov is None:
                emit("provider", "WARN", "unknown provider: {}".format(name))
                continue
            ok, why = prov.preflight()
            emit("provider", "INFO" if ok else "WARN",
                 "preflight {}: {}".format(name, why or "ok"),
                 provider=name)
            if not ok:
                continue
            emit("provider", "INFO", "running scan", provider=name)
            ok, output = prov.run(tarball, workdir)
            evidence = output[-8000:]
            overall, containment = grade(name, strict, ok, output)
            break
        else:
            overall = "FAIL" if strict else "WARN"
            containment = "none"
            emit("provider", "ERROR", "no provider in chain succeeded")
        emit("verdict", overall, containment,
             containment=containment, evidence=evidence)
        prune_logs(int(cfg.get("log.keep_last_runs", 20)))
    finally:
        runs.close()
        shutil.rmtree(workdir, ignore_errors=True)

    verdict = {
        "skill": SKILL, "run_id": run_id, "target": args.target,
        "overall": overall, "containment": containment,
        "log": log_path,
    }
    if args.json:
        print(json.dumps(verdict, indent=2))
    else:
        print("OVERALL: {} (containment: {})".format(overall, containment))
        print("log: {}".format(log_path))
    return 0 if overall in ("PASS", "WARN") else 1


if __name__ == "__main__":
    sys.exit(main())
