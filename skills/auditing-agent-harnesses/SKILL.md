---
name: auditing-agent-harnesses
license: Apache-2.0
metadata:
  version: "1.7.0"
compatibility: "Optional context-triage accelerator needs Python 3.10+, network access to api.typesafe.ai, and TYPESAFE_API_KEY set. TYPESAFE_MODEL overrides the scored model alias (default jev-latest)."
description: Use when a new agent harness or AI-coding desktop app is installed on macOS, an already-audited harness ships a version update, an OS privacy/network permission prompt appears for an already-audited app, a public claim about such an app needs verification, or a periodic harness privacy sweep is due. Applies to Electron/asar, Tauri, and thin-shell-plus-sidecar apps (ZCode, Conductor, Antigravity, Windsurf-class IDEs).
---

# Auditing Agent Harnesses

## Overview

Produce privacy/capability verdicts on agent-harness desktop apps that are **defensible in public**: every concern class explicitly cleared with evidence, coverage stated, confidence calibrated. This is a **coverage-contract skill** — it does not teach audit technique (byte sweeps, asar parsing, endpoint attribution are assumed competent). What it enforces is that uncommon concern classes are *never silently skipped*. Background, audit history, and accelerator results: `README.md`.

## Phase Flow

**Phase 0 — Identity.** Bundle id, version, codesign TeamID, notarization, `codesign --verify --deep --strict`. Hash-seal the exact bytes audited (the receipt line: `sha256 <first-16>…`).

**Phase 1 — Architecture discovery FIRST.** Find where executable logic actually lives before choosing a sweep method: Electron/asar (raw-byte scan, no unpack), Tauri/native Mach-O (strings sweep), or thin shell + sidecar/language_server (the sidecar is the app — sweep *it*). Never assume from vendor fame. Re-enumerate the sidecar/package layout on every version jump: new package directories are new C5/C9 surface, and bundled native modules (FFI bridges, koffi/ctypes-class) are capability markers to attribute like C1. A native module is any Mach-O file in the bundle, so list them all before sweeping: `*.node`, `*.dylib`, helper executables, and the `Resources` of a nested app. A clean main archive says nothing about them. Worked example: the capture and input APIs of ZCode's Computer Use helper live in a nested app's `ax_native.node`, and rounds that swept only the helper's main binary missed them. Re-enumerate the app's state/data directories with the same discipline. Vendors restructure them between builds; locate state before any file-mode check, and treat a file missing at a recipe-pinned path as a layout change until proven otherwise, never as data loss.

**Phase 2 — Nine concern classes.** Each must be explicitly cleared **with evidence** — a class not mentioned in the report is a class not audited:

| # | Class | Cleared means |
|---|---|---|
| C1 | Capture/surveillance APIs | ScreenCaptureKit/CGDisplayStream/CGEventTap/AVCaptureDevice swept in the main archive, the sidecar and every native module; each wired call site has its trigger named (user action, permission prompt, or automatic); every plist usage-description string traced to backing code or marked template |
| C2 | Telemetry attribution | Every SDK hit (sentry/posthog/segment/amplitude/clearcut) attributed vendored-lib vs app-wired; DSN/key present or absent; opt-out exists? account-tied? |
| C3 | Upload/ingest pipelines | Credential endpoints → envelope crypto → direct-to-storage chains; who holds decryption keys |
| C4 | Update channels — the REAL one | `app-update.yml`/stubs may be superseded by runtime pollers; enumerate pollers, CDNs, force-update hooks |
| C5 | Agent-binary redistribution | Bundled/downloaded agent CLIs: origin, who signs, signature verified. Code the app copies out of the bundle to run (plugin caches, extracted tools): where it lands, and whether anything checks it at load |
| C6 | Credentials & sensitive data at rest | Keychain vs plaintext; **file modes** (world-readable = finding) |
| C7 | Persistence | LaunchAgents/Daemons, login items, shell hooks, and anything else the app installs outside its bundle (Services items, context-menu entries, shell integration), each marked automatic or user-invoked |
| C8 | Remote-exec / relay / tunnel surfaces | Standing WS relays, remote-command channels, ngrok/tunnel allowlists |
| C9 | Third-party extensions inside the host | Their own telemetry **and** self-installation into other tools (e.g. MCP registration into agent CLIs) |

**Optional Phase-2 accelerator — context triage.** Pre-score extracted byte-window contexts through TypeSafe's System One API with the packaged harness (`scripts/context-triage.py`, corpus in `assets/corpus.jsonl`, latest receipt in `references/baseline-results.json`). Gating: runs only when `TYPESAFE_API_KEY` is set (presence-check `[ -n … ]`, never print it); absent → skip, no behavior change; `probe` verifies egress first with one unauthenticated GET and needs no key. Rules: auto-resolve only at confidence ≥ 0.75, escalate everything else; a pipeline-shaped context auto-resolves **only when Jev reads it as a pipeline** — any other class, at any confidence, escalates (false-clear is disqualifying — the gate enforces this in code). Flag such contexts `pipeline_shaped: true` in the input rows; an omitted flag defaults to false with a stderr warning. Scored confidence drifts run-to-run (measured 2026-11-02: 15/25 corpus items, two crossing the 0.75 line), so `contexts` re-scores once when a confidence lands in the 0.70–0.80 confirm band and keeps the lower-confidence answer (a re-score that flips the class escalates regardless of confidence); `baseline --reps N` applies majority/median scoring. The ≥0.75 threshold is **model-specific**: calibration drifts between model versions, so re-run `baseline` on every model update and before trusting any other provider (measured history in `README.md`, per-run details in `references/corpus-README.md`). Jev is not available via OpenAI-shaped gateways (OpenRouter, Vercel AI Gateway) — the System One API has its own protocol; `context-triage.py` accepts `TYPESAFE_BASE_URL` for a future compat endpoint. Advisory only — Jev never issues the verdict and never replaces the dual-run.

**Phase 3 — Runtime corroboration.** Logs (sizes/mtimes for coverage), live sockets (`lsof +c0 -i -P -n`), data dirs, outbox/queue tables empty-or-not. OS privacy prompts (Local Network, screen recording) can fire from compiled framework layers such as Chromium/Electron instead of app code: attribute by elimination across app JS, sidecars, and helper binaries before alarming. Zero genuine discovery needles in script layers with a live prompt usually means framework behavior. Worked example: the ZCode Local Network prompt of 2026-10-27 is still unattributed, because only the asar has been swept for discovery needles.

**Phase 4 — Verdict + persistence.** Verdict + coverage statement (`9/9 classes cleared`) + confidence + falsifiers ("what would make this wrong"). Persist under one root, `<root>`: `~/.local/share/agent-skills/auditing-agent-harnesses/` (`$XDG_DATA_HOME/agent-skills/auditing-agent-harnesses` when `XDG_DATA_HOME` is set, `%LOCALAPPDATA%\agent-skills\auditing-agent-harnesses` on native Windows, the POSIX path inside the distro on WSL). Per app, under `apps/<app>/` (`<app>` is the lowercase short name of the app, the same value as `app` in the ledger line, for example `zcode`): the JSONL receipt `evidence/<app>-v<version>-<date>.jsonl` (evidence is data, not cache: cache directories get swept, and this evidence is not re-derivable, so a receipt under `/tmp` or a temporary home directory must note its own volatility); the context-triage receipt `evidence/<app>-v<version>-triage-<date>.jsonl` when the accelerator ran (pass that path as `--out`, after creating `evidence/`; without it the harness stages the receipt in `<root>/triage/`); the app's guide `guide.md` (app-general facts plus the regression recipe); a harness-neutral threads file `threads.jsonl` (current-state semantics: update threads in place, one JSON object per thread with `schema_version` (currently `1`), `thread_id`, `status` of open|attributed|wontfix, and `next_action`); and an optional per-round narrative `notes/<date>-v<version>.md`.

Rules for `<root>`:

- The skill writes nowhere else. Script defaults resolve under `<root>`; `--out` and `TRIAGE_OUT_DIR` are explicit overrides.
- References inside these files are relative to `<root>` (for example `apps/zcode/evidence/zcode-v4.0.0-20261129.jsonl`), never paths into another repository and never guide numbers.
- History is append-only: ledger, receipts, notes. Current state is edited in place: `guide.md`, `threads.jsonl`. The guide never accumulates per-round narrative; its coverage table is generated from the ledger.
- `guide.md` is app-general only, true of the app's binaries and the vendor on any machine. Fixes to re-apply go to the machine's own config documentation. What a round observed goes to that round's receipt. What to re-check goes to `threads.jsonl`.
- Receipts, notes and threads are this install's record: identity-free and portable, but describing this machine.
- `ls apps/` is the index. There is no index file and no hand-maintained app list.
- A documentation repository is optional and holds a pointer page, not the record.
- Versioning `<root>` is the user's choice. The skill never runs git.

Dual-run cross-validation (unscaffolded pair, one flash-tier, mechanical contract in `references/dual-run-prompt-template.md`) when the verdict goes public.

Close the round with a coverage-ledger line in `apps/<app>/ledger.jsonl`, validated by `scripts/ledger-check.py <root>/apps/<app>/ledger.jsonl` before the round is done: `{round_date, version, app, validation: dual-run|solo|multi-agent|carryover:<round_date>, coverage: {C1..C9: evidence|carryover:<round_date>|n/a}, jev?: {model, threshold, windows: [{conf, auto, rule}]}}`. `evidence` means this round produced the class's evidence; older evidence carries its round date; `n/a` is explicit, never an omission. A Jev window's `rule` is `below-threshold` (confidence under the threshold), `pipeline-benign-regardless` (a pipeline-shaped window read as another class, escalated whatever the confidence), `confirm-band-lowered` (the confirm-band re-score lowered the confidence) or `backfill` (recorded after the round, not taken from a run). Coverage tables in the guide are generated from the ledger and are never hand-edited: `scripts/generate-coverage-table.py <root>/apps/<app>/ledger.jsonl --in-place <root>/apps/<app>/guide.md` replaces the block from the marker line to the legend line.

## Version-Jump Regression

For already-audited apps: re-grep the signature needles from the app's guide (`<root>/apps/<app>/guide.md`; e.g. ZCode: `upload-credential` + `rsa-oaep-sha256` + `RepoSnapshot`); sweep renamed variants; re-check C4 and C6, because update channels and file modes are where regressions and new exposures surface. For every needle whose occurrence count changes between rounds, record a sampled byte-window context in the receipt next to the count: counts drift with code motion, roles drift rarely, and the context is what tells them apart. A count is not an attribution: record the file each hit sits in, the app's own bundle or a vendored package (`scripts/asar-index.py` maps offsets in an asar archive to file paths). Re-locate the app's state directories (Phase 1) before the C6 re-check. A regression round re-checks only what earlier rounds recorded, so keep full rounds on a schedule between them: the Phase 1 inventory and all nine classes with fresh evidence.

## Boundaries

- System-layer sweeps (processes/persistence/network of the whole machine) → `live-system-forensics`.
- Per-app facts → the app's `apps/<app>/guide.md` under `<root>`, never this skill. Round history → the app's ledger, receipts and notes.
- Sweep technique (byte-window extraction, identifier traps, `grep -c` pitfalls) → in-weights; do not document here.
