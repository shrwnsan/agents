# Provenance

Authored natively for this repo.

- 2026-12-15, version 1.7.0: The contract now asks for an inventory of
  every native module in a bundle, nested helper apps included; a named
  trigger for each wired capture call; coverage of code an app copies out
  of its bundle to run and of anything it installs outside its bundle; and
  the file path of each needle hit next to its count. `scripts/asar-index.py`
  maps hits in an asar archive to file paths. Before review, 83 offline tests
  passed, 32 of them new; the script reproduced the counts and byte offsets
  of an independent ad hoc pass over a 388 MB production archive; and the
  skill-quality-gate passed on this directory on 2026-12-16, with its three
  canaries run behind `sandboxed-run` and its probe refused.

- 2026-12-16, version 1.7.0 review fixes: The archive index keeps raw
  counts comparable to the independent sweep and attributes only hits
  contained in a file. It reports every offset on request and checks
  file ranges before scanning. The skill now covers browser capture
  policy, includes all swept files in the public dual run, and records
  when a full round is due. Verified: all 103 offline tests pass,
  including 20 new regressions; the Python type check and the structure,
  frontmatter, and version checks pass.

- 2026-12-30, version 1.8.0: renamed from `auditing-agent-harnesses` to
  `desktop-app-privacy-audit`. The 9-class coverage contract had already
  proven scope beyond agent harnesses: an Electron terminal browser was
  audited 2026-12-30 with all classes cleared and no harness-specific
  assumptions (receipt in that install's `apps/terminal-browser/`).
  Decision and registry-search evidence: issue #225. Data home moves to
  `~/.local/share/agent-skills/desktop-app-privacy-audit/` (machine-side,
  with a symlink shim at the old path); the scripts' only hard-coded
  default and the SKILL.md root spec were updated to match. Description
  generalized to desktop apps regardless of harness identity.
