#!/usr/bin/env python3
"""Offline tests for asar-index.py.

Run from the skill directory:

    python3 scripts/tests/test_asar_index.py

The tests build small asar archives in memory with the same layout as the
real format: a 16-byte length prefix, a JSON header, then the file
contents back to back.
"""

import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

INDEX = Path(__file__).resolve().parents[1] / "asar-index.py"

FILES = {
    "out/main/index.js": b"const a='needle';const b='needle';\x00function f(){}",
    "out/host/index.js": b"needle in host",
    "node_modules/vendor/lib.js": b"needle needle in vendor",
    "node_modules/vendor/README.md": b"nothing here",
    "assets/deep/icon.png": b"\x89PNG needle",
    "package.json": b'{"name":"example"}',
}
NEEDLE_HITS = 6


def build_asar(files, unpacked=()):
    """Return the bytes of an asar holding ``files`` plus unpacked entries."""
    tree, data = {}, bytearray()
    for path, blob in files.items():
        node = tree
        for part in path.split("/")[:-1]:
            node = node.setdefault(part, {"files": {}})["files"]
        node[path.split("/")[-1]] = {"size": len(blob), "offset": str(len(data))}
        data += blob
    for path in unpacked:
        node = tree
        for part in path.split("/")[:-1]:
            node = node.setdefault(part, {"files": {}})["files"]
        node[path.split("/")[-1]] = {"size": 4096, "unpacked": True}
    return pack_asar(tree, data)


def pack_asar(tree, data=b""):
    # Layout: [4][header_size][payload_size][json_length] then the JSON,
    # padded to four bytes, then the file contents.
    header = json.dumps({"files": tree}).encode()
    body = header + b"\0" * (-len(header) % 4)
    prefix = struct.pack("<4I", 4, 8 + len(body), 4 + len(body), len(header))
    return prefix + body + bytes(data)


def run(*args):
    return subprocess.run(
        [sys.executable, str(INDEX), *[str(a) for a in args]],
        capture_output=True, text=True, timeout=5,
    )


class AsarCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.blob = build_asar(FILES)
        self.asar = self.write("app.asar", self.blob)
        self.plain = self.write("sidecar.cjs", b"alpha needle beta\nneedle")

    def write(self, name, blob):
        path = self.dir / name
        path.write_bytes(blob)
        return path

    def ok(self, *args):
        r = run(*args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout

    def fails(self, *args, contains=""):
        r = run(*args)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        if contains:
            self.assertIn(contains, r.stderr)
        return r.stderr


class IndexTests(AsarCase):
    def test_index_counts_files_per_top_level_directory(self):
        rows = [line.split("\t") for line in self.ok("index", self.asar).splitlines()]
        self.assertEqual(
            [(path, int(files)) for files, _, path in rows],
            [("assets", 1), ("node_modules", 2), ("out", 2), ("package.json", 1)],
        )
        sizes = {path: int(size) for _, size, path in rows}
        self.assertEqual(sizes["out"], len(FILES["out/main/index.js"]) + len(FILES["out/host/index.js"]))

    def test_index_depth_groups_by_more_path_components(self):
        rows = [line.split("\t") for line in self.ok("index", self.asar, "--depth", 2).splitlines()]
        self.assertEqual(
            [(path, int(files)) for files, _, path in rows],
            [("assets/deep", 1), ("node_modules/vendor", 2), ("out/host", 1), ("out/main", 1), ("package.json", 1)],
        )

    def test_index_lists_unpacked_entries_separately(self):
        asar = self.write("unpacked.asar", build_asar(FILES, unpacked=["out/native/addon.node"]))
        out = self.ok("index", asar)
        self.assertIn("1\t-\t<unpacked", out)
        self.assertNotIn("addon.node", out)
        self.assertNotIn("out/native", out)

    def test_index_does_not_count_internal_links_as_unpacked(self):
        blob = pack_asar({
            "main.js": {"size": 3, "offset": "0"},
            "alias.js": {"link": "main.js"},
            "loose.js": {"size": 7, "unpacked": True},
        }, b"abc")
        out = self.ok("index", self.write("link.asar", blob))
        self.assertIn("1\t3\tmain.js", out)
        self.assertIn("1\t-\t<unpacked", out)
        self.assertNotIn("2\t-\t<unpacked", out)

    def test_index_rejects_a_depth_below_one(self):
        self.fails("index", self.asar, "--depth", 0)


class FilesTests(AsarCase):
    def test_files_under_a_prefix_are_largest_first(self):
        out = self.ok("files", self.asar, "out")
        lines = out.splitlines()
        self.assertEqual(lines[0], "2 files under out")
        self.assertEqual(
            [line.split("\t")[1] for line in lines[1:]],
            ["out/main/index.js", "out/host/index.js"],
        )

    def test_prefix_matches_directories_only_by_name_boundary(self):
        asar = self.write("boundary.asar", build_asar({"out/main/index.js": b"a", "out/mainly/x.js": b"bb"}))
        out = self.ok("files", asar, "out/main")
        self.assertEqual(out.splitlines(), ["1 files under out/main", "1\tout/main/index.js"])

    def test_limit_caps_the_rows(self):
        out = self.ok("files", self.asar, "", 2)
        self.assertEqual(len(out.splitlines()), 3)


class CountTests(AsarCase):
    def test_count_splits_first_party_from_everything_else(self):
        out = self.ok("count", self.asar, "--first-party", "out", "needle")
        self.assertIn("needle\tneedle\tn=6\tfirst-party=3\tother=3", out)
        self.assertIn("  2\tout/main/index.js", out)
        self.assertIn("  1\tout/host/index.js", out)
        self.assertIn("  2\tnode_modules/vendor/lib.js", out)
        self.assertIn("  1\tassets/deep/icon.png", out)

    def test_count_without_a_first_party_prefix_reports_the_total_only(self):
        out = self.ok("count", self.asar, "needle")
        self.assertIn("needle\tneedle\tn=6", out)
        self.assertNotIn("first-party", out)

    def test_first_party_prefix_accepts_a_trailing_slash(self):
        out = self.ok("count", self.asar, "--first-party", "out/", "needle")
        self.assertIn("first-party=3\tother=3", out)

    def test_zero_hits_report_zero_and_no_paths(self):
        out = self.ok("count", self.asar, "absent-needle")
        self.assertEqual(out.splitlines(), ["needle\tabsent-needle\tn=0"])

    def test_offsets_point_at_the_needle(self):
        out = self.ok("count", self.asar, "--offsets", "needle")
        offsets = [int(n) for n in re.findall(r"@(\d+)", out)]
        self.assertEqual(len(offsets), NEEDLE_HITS)
        for off in offsets:
            self.assertEqual(self.blob[off:off + len(b"needle")], b"needle")

    def test_many_paths_are_capped_with_a_remaining_count(self):
        files = {f"lib{i}/x.js": b"needle" for i in range(15)}
        asar = self.write("many.asar", build_asar(files))
        out = self.ok("count", asar, "needle")
        self.assertIn("n=15", out)
        self.assertIn("+3 more paths", out)

    def test_offsets_list_every_hit_when_the_summary_would_be_capped(self):
        files = {f"lib{i}/x.js": b"needle" for i in range(15)}
        blob = build_asar(files)
        asar = self.write("many.asar", blob)
        out = self.ok("count", asar, "--offsets", "needle")
        start = len(blob) - 15 * len(b"needle")
        rows = [f"  1\t{path}\t@{start + i * len(b'needle')}" for i, path in enumerate(files)]
        self.assertEqual(out.splitlines(), ["needle\tneedle\tn=15", *rows])

    def test_cross_file_hits_keep_the_raw_count_without_file_attribution(self):
        blob = build_asar({"out/first.js": b"nee", "lib/second.js": b"dle", "out/actual.js": b"needle"})
        asar = self.write("cross-file.asar", blob)
        out = self.ok("count", asar, "--first-party", "out", "--offsets",
                      "--context", 3, "--max-contexts", 1, "needle")
        first = len(blob) - 2 * len(b"needle")
        self.assertIn("needle\tneedle\tn=2\tfirst-party=1\tother=0\tunattributed=1", out)
        self.assertIn(f"  1\t<unattributed>\t@{first}", out)
        self.assertIn(f"  1\tout/actual.js\t@{first + len(b'needle')}", out)
        self.assertIn(f"--- needle needle @ {first} <unattributed>", out)
        self.assertNotIn("out/first.js", out)

    def test_archive_header_hits_do_not_match_any_first_party_prefix(self):
        asar = self.write("header-hit.asar", build_asar({"needle.js": b"none"}))
        out = self.ok("count", asar, "--first-party", "", "needle")
        self.assertIn("needle\tneedle\tn=1\tfirst-party=0\tother=0\tunattributed=1", out)
        self.assertIn("  1\t<unattributed>", out)

    def test_empty_member_does_not_hide_the_next_files_first_byte(self):
        asar = self.write("empty-member.asar", build_asar({"out/empty.js": b"", "out/main.js": b"needle"}))
        out = self.ok("count", asar, "--first-party", "out", "needle")
        self.assertIn("needle\tneedle\tn=1\tfirst-party=1\tother=0", out)
        self.assertIn("  1\tout/main.js", out)

    def test_deduplicated_payload_lists_both_paths_and_counts_the_offset_once(self):
        blob = pack_asar({
            "out": {"files": {"main.js": {"size": 6, "offset": "0"}}},
            "lib": {"files": {"copy.js": {"size": 6, "offset": "0"}}},
        }, b"needle")
        asar = self.write("deduplicated.asar", blob)
        out = self.ok("count", asar, "--first-party", "out/", "--offsets", "needle")
        start = len(blob) - len(b"needle")
        self.assertIn("needle\tneedle\tn=1\tfirst-party=1\tother=0", out)
        self.assertIn(f"  1\tout/main.js\t@{start}", out)
        self.assertIn(f"  1\tlib/copy.js\t@{start}", out)

    def test_fixed_string_offsets_do_not_overlap(self):
        target = self.write("overlap.txt", b"aaaaa")
        out = self.ok("count", target, "--plain", "--offsets", "aa")
        self.assertEqual(out.splitlines(), ["needle\taa\tn=2", "  2\toverlap.txt\t@0 @2"])

    def test_long_offset_row_is_complete(self):
        target = self.write("many-hits.txt", b"aa" * 4098)
        lines = self.ok("count", target, "--plain", "--offsets", "aa").splitlines()
        self.assertEqual(lines[0], "needle\taa\tn=4098")
        self.assertEqual(lines[1].split("\t")[-1].split(), [f"@{i * 2}" for i in range(4098)])

    def test_empty_needle_is_refused(self):
        self.fails("count", self.plain, "--plain", "", contains="needle")

    def test_plain_file_counts_without_an_archive(self):
        out = self.ok("count", self.plain, "--plain", "needle")
        self.assertIn("needle\tneedle\tn=2", out)
        self.assertIn("  2\tsidecar.cjs", out)

    def test_file_that_is_not_an_archive_is_refused_not_guessed(self):
        self.fails("count", self.plain, "needle", contains="--plain")

    def test_needle_that_starts_with_a_dash_needs_a_separator(self):
        out = self.ok("count", self.plain, "--plain", "--", "-needle-")
        self.assertIn("n=0", out)


class ContextTests(AsarCase):
    def test_context_names_the_file_and_the_window(self):
        out = self.ok("ctx", self.plain, "--plain", 6, 5)
        lines = out.splitlines()
        self.assertEqual(lines[0], "--- sidecar.cjs @ 6 (window 1..11)")
        self.assertEqual(lines[1], "lpha needl")

    def test_window_is_clamped_to_the_file(self):
        out = self.ok("ctx", self.plain, "--plain", 0, 50)
        self.assertIn("(window 0..24)", out)

    def test_context_replaces_non_printable_bytes(self):
        target = self.write("ctl.bin", b"ab\x1b[31m\x00\nred\x7fzz")
        out = self.ok("ctx", target, "--plain", 4, 20)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\x00", out)
        self.assertNotIn("\x7f", out)
        self.assertEqual(len(out.splitlines()), 2)
        self.assertTrue(all(32 <= ord(c) <= 126 for c in out.splitlines()[1]))

    def test_offset_past_the_end_is_refused(self):
        self.fails("ctx", self.plain, "--plain", 99, contains="offset")

    def test_count_prints_at_most_max_contexts_windows(self):
        out = self.ok("count", self.plain, "--plain", "--context", "3", "--max-contexts", "1", "needle")
        self.assertEqual(out.count("--- needle needle @"), 1)
        self.assertIn("n=2", out)


class RegexTests(AsarCase):
    def test_matches_are_counted_per_file_inside_the_prefix(self):
        out = self.ok("rx", self.asar, "out/main", r"const \w")
        self.assertEqual(out.splitlines(), [
            "2 distinct matches under out/main",
            "1\tconst a\tout/main/index.js x1",
            "1\tconst b\tout/main/index.js x1",
        ])

    def test_files_outside_the_prefix_are_not_searched(self):
        out = self.ok("rx", self.asar, "out/host", r"const \w")
        self.assertEqual(out.splitlines(), ["0 distinct matches under out/host"])

    def test_limit_and_remaining_count(self):
        files = {f"d/f{i}.js": f"v{i}".encode() for i in range(5)}
        asar = self.write("rx.asar", build_asar(files))
        out = self.ok("rx", asar, "d", r"v\d", 2)
        self.assertEqual(out.splitlines()[-1], "… 3 more")

    def test_bad_regular_expression_is_refused(self):
        self.fails("rx", self.asar, "out", "(", contains="regular expression")

    def test_start_and_end_anchors_apply_to_each_member(self):
        asar = self.write("anchored.asar", build_asar({"lib/one.js": b"x", "out/two.js": b"needle"}))
        out = self.ok("rx", asar, "out", r"\Aneedle\Z")
        self.assertEqual(out.splitlines(), ["1 distinct matches under out", "1\tneedle\tout/two.js x1"])

    def test_regex_does_not_look_into_the_previous_member(self):
        asar = self.write("lookbehind.asar", build_asar({"lib/one.js": b"prefix", "out/two.js": b"needle"}))
        out = self.ok("rx", asar, "out", r"(?<=prefix)needle")
        self.assertEqual(out.splitlines(), ["0 distinct matches under out"])

    def test_regex_respects_prefix_for_shared_payload(self):
        blob = pack_asar({
            "out": {"files": {"main.js": {"size": 6, "offset": "0"}}},
            "lib": {"files": {"copy.js": {"size": 6, "offset": "0"}}},
        }, b"needle")
        asar = self.write("shared.asar", blob)
        self.assertIn("2\tneedle\tlib/copy.js x1, out/main.js x1", self.ok("rx", asar, "", r"\Aneedle"))
        self.assertIn("1\tneedle\tout/main.js x1", self.ok("rx", asar, "out", r"\Aneedle"))

    def test_context_dependent_empty_regex_match_is_refused(self):
        self.fails("rx", self.asar, "out", r"(?=needle)", contains="empty string")


class MalformedArchiveTests(AsarCase):
    def test_file_shorter_than_a_header_is_refused(self):
        self.fails("index", self.write("short.asar", b"\x04\x00\x00"), contains="shorter")

    def test_file_without_the_asar_prefix_is_refused(self):
        self.fails("index", self.plain, contains="not an asar")

    def test_truncated_archive_is_refused(self):
        asar = self.write("cut.asar", self.blob[:-5])
        self.fails("count", asar, "needle", contains="truncated")

    def test_header_that_is_not_json_is_refused(self):
        header = b"this is not json"
        blob = struct.pack("<4I", 4, 8 + len(header), 4 + len(header), len(header)) + header + b"data"
        self.fails("index", self.write("bad.asar", blob), contains="JSON")

    def test_header_length_that_overruns_the_file_is_refused(self):
        blob = struct.pack("<4I", 4, 10_000, 12, 8) + b"{}"
        self.fails("index", self.write("overrun.asar", blob), contains="header length")

    def test_header_end_is_checked_even_when_all_files_are_unpacked(self):
        blob = build_asar({}, unpacked=["loose.js"])
        blob = blob[:4] + struct.pack("<I", len(blob) + 4) + blob[8:]
        self.fails("index", self.write("bad-length.asar", blob), contains="header length")

    def test_invalid_member_sizes_are_refused(self):
        for size in (-1, 1.5, True, "1"):
            with self.subTest(size=size):
                blob = pack_asar({"main.js": {"size": size, "offset": "0"}}, b"ab")
                self.fails("index", self.write("bad-size.asar", blob), contains="malformed")

    def test_offset_must_be_an_ascii_decimal_string(self):
        for offset in (0, "٠"):
            with self.subTest(offset=offset):
                blob = pack_asar({"main.js": {"size": 1, "offset": offset}}, b"a")
                self.fails("index", self.write("bad-offset.asar", blob), contains="malformed")

    def test_in_bounds_pickle_length_mismatch_is_refused(self):
        blob = build_asar({"main.js": b"a"})
        payload_size = struct.unpack_from("<I", blob, 8)[0]
        for field, value in [(8, payload_size - 4), (4, payload_size + 8)]:
            with self.subTest(field=field):
                modified = bytearray(blob + b"\0" * 4)
                struct.pack_into("<I", modified, field, value)
                self.fails("index", self.write("bad-pickle.asar", modified), contains="header length")

    def test_unpacked_file_requires_size_but_unpacked_link_does_not(self):
        missing_size = pack_asar({"loose.js": {"unpacked": True}})
        self.fails("index", self.write("bad-unpacked.asar", missing_size), contains="malformed")
        link = pack_asar({"loose-link.js": {"link": "loose.js", "unpacked": True}})
        self.assertIn("1\t-\t<unpacked", self.ok("index", self.write("unpacked-link.asar", link)))

    def test_member_ranges_must_not_overlap(self):
        blob = pack_asar({
            "first.js": {"size": 2, "offset": "0"},
            "second.js": {"size": 2, "offset": "1"},
        }, b"abc")
        self.fails("index", self.write("overlap.asar", blob), contains="overlap")

    def test_missing_offset_is_not_an_implicit_unpacked_flag(self):
        blob = pack_asar({"main.js": {"size": 3}})
        self.fails("index", self.write("missing-offset.asar", blob), contains="malformed")

    def test_missing_file_is_refused(self):
        self.fails("index", self.dir / "missing.asar", contains="missing.asar")


class ReadOnlyTests(AsarCase):
    def test_nothing_is_written_to_the_target(self):
        before = hashlib.sha256(self.blob).hexdigest()
        for args in (("index", self.asar), ("files", self.asar, "out"),
                     ("count", self.asar, "--first-party", "out", "--context", "5", "needle"),
                     ("rx", self.asar, "out", "needle"), ("ctx", self.asar, 100)):
            self.ok(*args)
        self.assertEqual(hashlib.sha256(self.asar.read_bytes()).hexdigest(), before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["app.asar", "sidecar.cjs"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
