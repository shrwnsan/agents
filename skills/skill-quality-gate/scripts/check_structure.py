#!/usr/bin/env python3
"""Static structure validator for an agent skill directory.

Checks (phase "structure"):
  1. SKILL.md exists and has content after the frontmatter fence
     (fence presence check only -- deep parsing lives in check_frontmatter.py).
  2. Internal references: path-like tokens in SKILL.md / README.md that are
     relative and resolve inside the skill dir must exist. A path under a
     dot-folder the skill does not ship, such as `.agents/config.yml`, names
     a file in the user's project; it is reported as SKIP, not checked.
     Paths outside the skill directory are reported separately as SKIP.
  3. scripts/*.sh and scripts/*.py must be non-empty; .sh files need the
     executable bit and a shebang (WARN-level). No syntax checking here.
  4. Unexpected top-level entries are reported as informational SKIP.

Usage: python3 check_structure.py <skill-dir> [--json] [--self-test]
Exit codes: 0 = no FAIL findings, 1 = at least one FAIL, 2 = usage/IO error.
Python 3.9+, stdlib only.
"""

import argparse
import json
import os
import re
import sys
import tempfile
from urllib.parse import unquote

PHASE = "structure"
ALLOWED_EXT = (".md", ".sh", ".py", ".js", ".ts", ".json", ".yml", ".yaml", ".txt")
ALLOWED_TOP = {"SKILL.md", "README.md", "scripts", "references", "examples", "assets"}
SCRIPT_EXT = (".sh", ".py")

# Markdown link targets: [text](target "optional title")
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*([^)\s]+)(?:\s+\"[^\"]*\")?\s*\)")
# Bare path-like tokens; excludes markdown noise chars. Inline-code spans are
# scanned too (that is where `scripts/foo.py` style references live).
TOKEN_RE = re.compile(r"[^\s`<>\"'(),;=\[\]|]+")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


class IoError(Exception):
    """Unreadable file / directory -- maps to exit code 2."""


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError as exc:
        raise IoError("cannot read {}: {}".format(path, exc.strerror or exc))


def strip_fenced(lines):
    """Drop lines inside ``` / ~~~ fenced code blocks (example commands are
    not documentation references)."""
    out, inside = [], False
    for line in lines:
        if FENCE_RE.match(line):
            inside = not inside
            continue
        if not inside:
            out.append(line)
    return out


def extract_ref_tokens(lines):
    """Path-like tokens worth checking: contain '/', end in an allowed
    extension, and are not URLs / absolute / home-relative / pure anchors /
    glob patterns."""
    text = "\n".join(lines)
    candidates = [m.group(1) for m in LINK_RE.finditer(text)]
    candidates.extend(m.group(0).rstrip(".,;:!?") for m in TOKEN_RE.finditer(text))

    tokens, seen = [], set()
    for raw in candidates:
        tok = unquote(raw).strip()
        if "#" in tok:  # strip fragment; a pure anchor reduces to ""
            tok = tok[: tok.index("#")]
        if not tok or "/" not in tok:
            continue
        if tok.startswith(("/", "~")) or SCHEME_RE.match(tok):
            continue
        if "*" in tok or "?" in tok:  # glob pattern, not a literal reference
            continue
        if not tok.lower().endswith(ALLOWED_EXT):
            continue
        if tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    return tokens


def check_skill_md(root, findings):
    path = os.path.join(root, "SKILL.md")
    if not os.path.isfile(path):
        findings.append(("FAIL", "SKILL.md is missing"))
        return
    text = read_text(path)
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        # No frontmatter fence: the whole file counts as body content.
        # (Deep frontmatter validation is check_frontmatter.py's job.)
        if not text.strip():
            findings.append(("FAIL", "SKILL.md is empty"))
        else:
            findings.append(("PASS", "SKILL.md present with content (no frontmatter fence)"))
        return
    close = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            close = idx
            break
    if close is None:
        findings.append(("FAIL", "SKILL.md frontmatter fence is not closed (no closing '---')"))
        return
    if "\n".join(lines[close + 1:]).strip():
        findings.append(("PASS", "SKILL.md present with content after frontmatter"))
    else:
        findings.append(("FAIL", "SKILL.md has no content after the frontmatter block"))


def is_project_path(base, tok):
    # normpath first: ".cfg/../references/x.md" names a bundle file, not a project
    # path. lexists: a shipped dot-entry that is a dangling symlink still counts
    # as shipped, so references under it are checked, not skipped.
    parts = [p for p in os.path.normpath(tok).split("/") if p not in ("", ".")]
    first = parts[0] if parts else ""
    return first.startswith(".") and first != ".." and not os.path.lexists(os.path.join(base, first))


CROSS_SKILL_RE = re.compile(r"\bskills?'s?\b")


def is_cross_skill_pointer(lines, tok):
    """True when every occurrence of `tok` sits in prose that attributes the
    path to another skill ("the <name> skill's `path/to.md`"). Such pointers
    resolve against the other skill's directory, not this one."""
    hits = 0
    attributed = 0
    for line in lines:
        if tok not in line:
            continue
        hits += 1
        if CROSS_SKILL_RE.search(line):
            attributed += 1
    return hits > 0 and hits == attributed


def check_references(root, findings):
    checked, dangling, project, outside = 0, 0, [], []
    for fname in ("SKILL.md", "README.md"):
        path = os.path.join(root, fname)
        if not os.path.isfile(path):
            continue
        base = os.path.dirname(path)
        for tok in extract_ref_tokens(strip_fenced(read_text(path).splitlines())):
            resolved = os.path.normpath(os.path.join(base, tok))
            inside = resolved == root or resolved.startswith(root + os.sep)
            if not inside:
                outside.append("{}: {}".format(fname, tok))
                continue
            if is_project_path(base, tok):
                project.append("{}: {}".format(fname, tok))
                continue
            checked += 1
            if os.path.exists(resolved):
                continue
            if is_cross_skill_pointer(read_text(path).splitlines(), tok):
                # Prose pointing into a DIFFERENT skill (e.g. "the
                # long-video-to-short skill's `references/x.md`") — the file
                # lives in another skill's directory, not this one.
                findings.append((
                    "SKIP",
                    "cross-skill pointer does not resolve inside this skill "
                    "(informational, not checked): {} -> {}".format(fname, tok),
                ))
                continue
            dangling += 1
            findings.append((
                "FAIL",
                "dangling reference: {} references '{}' (not found: {})".format(
                    fname, tok, os.path.relpath(resolved, root)
                ),
            ))
    if checked and not dangling:
        findings.append(("PASS", "all {} internal reference(s) resolve".format(checked)))
    if project:
        findings.append((
            "SKIP",
            "project paths under dot-folders the skill does not ship "
            "(informational, not checked): " + ", ".join(project),
        ))
    if outside:
        findings.append((
            "SKIP",
            "references outside the skill directory "
            "(informational, not checked): " + ", ".join(outside),
        ))


def first_line(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.readline()
    except OSError as exc:
        raise IoError("cannot read {}: {}".format(path, exc.strerror or exc))


def check_scripts(root, findings):
    scripts = os.path.join(root, "scripts")
    if not os.path.isdir(scripts):
        return
    try:
        names = sorted(os.listdir(scripts))
    except OSError as exc:
        raise IoError("cannot list {}: {}".format(scripts, exc.strerror or exc))

    sane, mark = 0, len(findings)
    for name in names:
        if not name.lower().endswith(SCRIPT_EXT):
            continue
        path = os.path.join(scripts, name)
        if not os.path.isfile(path):
            continue
        rel = "scripts/{}".format(name)
        if os.path.getsize(path) == 0:
            findings.append(("FAIL", "{} is empty".format(rel)))
            continue  # shebang/exec warnings are noise on an empty file
        sane += 1
        if name.lower().endswith(".sh"):
            if not os.stat(path).st_mode & 0o111:
                findings.append(("WARN", "{} is not executable".format(rel)))
            if not first_line(path).startswith("#!"):
                findings.append(("WARN", "{} has no shebang on line 1".format(rel)))
    if sane and not any(lvl in ("FAIL", "WARN") for lvl, _ in findings[mark:]):
        findings.append(("PASS", "scripts/: {} script file(s) non-empty with sane modes".format(sane)))


def check_top_level(root, findings):
    try:
        entries = sorted(os.listdir(root))
    except OSError as exc:
        raise IoError("cannot list {}: {}".format(root, exc.strerror or exc))
    extra = [e for e in entries if e not in ALLOWED_TOP]
    if extra:
        findings.append((
            "SKIP",
            "unexpected top-level entries (informational, not a failure): " + ", ".join(extra),
        ))


def self_test():
    """Fixture test for the reference check. Returns an exit code."""
    with tempfile.TemporaryDirectory(prefix="structure-selftest-") as root:
        os.makedirs(os.path.join(root, "references"))
        os.makedirs(os.path.join(root, ".claude-plugin"))
        with open(os.path.join(root, "references", "ok.md"), "w") as fh:
            fh.write("ok\n")
        os.symlink("no-such-target", os.path.join(root, ".dangling"))
        with open(os.path.join(root, "SKILL.md"), "w") as fh:
            fh.write(
                "---\nname: fixture\n---\n"
                "See `references/ok.md` and `references/missing.md`.\n"
                "Copy the example to `.agents/project-config.yml` or `./.agents/local.yml`.\n"
                "The manifest is `.claude-plugin/plugin.json`.\n"
                "The linked copy is `.dangling/x.md`.\n"
                "The normalized path is `.cfg/../references/missing2.md`.\n"
            )
        findings = []
        check_references(root, findings)
        with open(os.path.join(root, "SKILL.md"), "w") as fh:
            fh.write("See `references/ok.md` and `../outside/x.md`.\n")
        cross_findings = []
        with open(os.path.join(root, "SKILL.md"), "w") as fh:
            fh.write(
                "Copy it from the `long-video-to-short` skill's `references/on-camera.md`.\n"
                "Also `references/missing.md` in this skill.\n"
            )
        cross_findings = []
        check_references(root, cross_findings)
        mixed_findings = []
        with open(os.path.join(root, "SKILL.md"), "w") as fh:
            fh.write("See `references/ok.md` and `../outside/x.md`.\n")
        check_references(root, mixed_findings)
        with open(os.path.join(root, "SKILL.md"), "w") as fh:
            fh.write("See `../outside/x.md`.\n")
        outside_findings = []
        check_references(root, outside_findings)
    fails = " ".join(msg for lvl, msg in findings if lvl == "FAIL")
    skips = " ".join(msg for lvl, msg in findings if lvl == "SKIP")
    checks = [
        ("missing-bundle-file-fails", "'references/missing.md'" in fails),
        ("existing-bundle-file-passes", "'references/ok.md'" not in fails),
        ("project-dot-folder-skipped",
         ".agents/project-config.yml" in skips and "project-config.yml" not in fails),
        ("dot-slash-project-path-skipped", "./.agents/local.yml" in skips and "local.yml" not in fails),
        ("shipped-dot-folder-still-checked", "'.claude-plugin/plugin.json'" in fails),
        ("dangling-dot-symlink-still-checked", "'.dangling/x.md'" in fails),
        ("normalized-dot-prefix-still-checked", "'.cfg/../references/missing2.md'" in fails),
        ("outside-path-not-counted-as-internal",
         ("PASS", "all 1 internal reference(s) resolve") in mixed_findings),
        ("outside-path-skipped-separately",
         any(lvl == "SKIP" and "outside the skill directory" in msg
             and "../outside/x.md" in msg and "dot-folders" not in msg
             for lvl, msg in mixed_findings)),
        ("cross-skill-pointer-skipped",
         any(lvl == "SKIP" and "cross-skill pointer" in msg
             and "references/on-camera.md" in msg for lvl, msg in cross_findings)),
        ("cross-skill-line-not-dangling-fail",
         not any(lvl == "FAIL" and "references/on-camera.md" in msg
                 for lvl, msg in cross_findings)),
        ("same-file-plain-dangling-still-fails",
         any(lvl == "FAIL" and "references/missing.md" in msg
             for lvl, msg in cross_findings)),
        ("only-outside-path-no-internal-pass",
         not any(lvl == "PASS" for lvl, _ in outside_findings)
         and any(lvl == "SKIP" and "../outside/x.md" in msg
                 for lvl, msg in outside_findings)),
    ]
    ok = True
    for name, passed in checks:
        print("{}  [self-test] {}".format("PASS" if passed else "FAIL", name))
        ok = ok and passed
    print("SELF-TEST: {}".format("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate agent skill directory structure (SKILL.md, internal refs, scripts/)."
    )
    parser.add_argument("skill_dir", nargs="?", help="path to the skill directory")
    parser.add_argument("--json", action="store_true", help="emit a single JSON object to stdout")
    parser.add_argument("--self-test", action="store_true",
                        help="run the reference-check self-test on a fixture and exit")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()
    if not args.skill_dir:
        parser.error("skill_dir is required unless --self-test")
    root = os.path.abspath(args.skill_dir)
    if not os.path.isdir(root):
        print("error: not a directory: {}".format(args.skill_dir), file=sys.stderr)
        return 2

    findings = []
    try:
        check_skill_md(root, findings)
        check_references(root, findings)
        check_scripts(root, findings)
        check_top_level(root, findings)
    except IoError as exc:
        print("error: {}".format(exc), file=sys.stderr)
        return 2

    levels = [lvl for lvl, _ in findings]
    overall = "FAIL" if "FAIL" in levels else ("WARN" if "WARN" in levels else "PASS")
    if args.json:
        print(json.dumps(
            {
                "skill": args.skill_dir,
                "findings": [{"level": lvl, "phase": PHASE, "message": msg} for lvl, msg in findings],
                "overall": overall,
            },
            indent=2,
        ))
    else:
        for lvl, msg in findings:
            print("{}  [{}] {}".format(lvl, PHASE, msg))
        print("OVERALL: {}".format(overall))
    return 1 if overall == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
