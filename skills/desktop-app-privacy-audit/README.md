# desktop-app-privacy-audit

Privacy/capability audits for agent-harness desktop apps (Electron/asar,
Tauri, thin-shell-plus-sidecar) on macOS, producing verdicts that are
defensible in public. The operational contract lives in
[`SKILL.md`](SKILL.md); this README carries the background, history, and
measured results that an agent does not need at audit time.

## Background

The skill is a **coverage-contract skill**: it does not teach audit
technique (byte sweeps, asar parsing, endpoint attribution are assumed
competent). It exists because the failure mode of real audit rounds was
silent omission — earlier rounds missed the real update channel (C4),
credential file modes (C6), and capture-API sweeps (C1) before the
coverage rule existed. Provenance and validation history (six blind
baselines, adoption timeline):
[docs/research-002](https://github.com/shrwnsan/agents/blob/main/docs/research-002-context-triage-baseline.md).

## What a round produces

A round closes with a verdict and a coverage statement (every concern
class, evidence per class) plus falsifiers. Under the app's directory in
the data home it writes a JSONL forensics receipt in `evidence/`, one
validated coverage-ledger line in `ledger.jsonl`, an updated
`threads.jsonl`, and the app's `guide.md` at its current state. A
per-round narrative in `notes/` is optional. Public verdicts additionally
require a dual-run reproducer following the mechanical contract in
`references/dual-run-prompt-template.md`.

## Data home (since 1.6.0)

The skill writes everything under one root and nowhere else:
`~/.local/share/agent-skills/desktop-app-privacy-audit/`, or
`$XDG_DATA_HOME/agent-skills/desktop-app-privacy-audit/` when
`XDG_DATA_HOME` is set to an absolute path (a relative value is invalid
under the XDG specification, and the scripts ignore it). On native Windows
the root is `%LOCALAPPDATA%\agent-skills\desktop-app-privacy-audit`. WSL
uses the POSIX path inside the distro. `<app>` is the lowercase short
name of the app, the value of `app` in the ledger line. The layout is
app-first, so `ls apps/` lists the audited apps. There is no index file
and no hand-maintained app list.

| Path under the root | Purpose | Semantics |
|---|---|---|
| `README.md` | Optional note on the layout, written by the user. The skill does not write it. | Edited in place |
| `baseline/triage-baseline-<ts>.json` | Unpinned calibration runs of `context-triage.py baseline` | Append-only |
| `triage/triage-contexts-<ts>.jsonl` | `context-triage.py contexts` runs without `--out` | Staging area |
| `apps/<app>/guide.md` | App-general facts and the regression recipe | Edited in place; never accumulates per-round narrative |
| `apps/<app>/ledger.jsonl` | One validated line per round | Append-only |
| `apps/<app>/threads.jsonl` | Open threads, one JSON object per thread | Edited in place |
| `apps/<app>/notes/<date>-v<version>.md` | Per-round narrative, optional | Append-only |
| `apps/<app>/evidence/` | Receipts: `<app>-v<version>-<date>.jsonl` and `<app>-v<version>-triage-<date>.jsonl` | Append-only |

References inside these files are relative to the root, for example
`apps/zcode/evidence/zcode-v4.0.0-20261129.jsonl`. They never name
another repository or a guide number.

`guide.md` holds only what is true of the app's binaries and the vendor on
any machine: identity, a verdict timeline by version, the regression
recipe with its needle expectations, standing attributions, a capability
inventory, update channels, vendor-side residuals, and references. It is
edited in place and never accumulates per-round narrative. Its verdict
timeline is keyed by version. Its coverage table has one row per round and
is generated from the ledger, never written by hand.
Content that belongs to one install goes elsewhere. Fixes to re-apply go
to that machine's own configuration documentation, what a round observed
goes to that round's receipt, and what to re-check goes to `threads.jsonl`.
Receipts, notes and threads stay this install's record. They are
identity-free and portable, but they describe this machine.

A documentation repository is optional. It holds a pointer page, not the
record. Versioning the root is the user's choice; the skill never runs
git.

`context-triage.py` writes a default receipt to `baseline/` or `triage/`
and creates that directory on first use with mode 0700. Missing parents,
including the root itself, get the default mode. It creates nothing under
`apps/`, so `apps/<app>/evidence/` has to exist before `--out` names a
file in it, and a missing directory, or one the receipt cannot be written
to, is refused before anything is scored.
To write a triage receipt straight to its canonical name, pass `--out` with
`<root>/apps/<app>/evidence/<app>-v<version>-triage-<date>.jsonl`. A
receipt left in `triage/` can be moved and renamed to that path
afterwards. `<date>` in file names is `YYYYMMDD`, as in `20261129`. The
ledger's `round_date` is `YYYY-MM-DD`.

## Skill files

| Path | Purpose |
|---|---|
| `SKILL.md` | Operational contract: phases, concern classes, gates |
| `scripts/context-triage.py` | Context-triage harness (probe + baseline + contexts modes) |
| `scripts/ledger-check.py` | Enum-locks the per-round coverage ledger (Phase 4 artifact) |
| `scripts/generate-coverage-table.py` | Renders a ledger as the guide's coverage table (build artifact); `--in-place GUIDE.md` splices it into a guide |
| `scripts/asar-index.py` | Read-only archive inventory, file attribution for fixed-string hits, file-scoped regex search, and byte windows |
| `scripts/tests/` | Offline tests for the harness, the ledger tooling and the asar index. The harness tests run against a loopback mock with a placeholder key (no real key, no network); the index tests build small archives in memory. From the skill directory: `python3 -B -m unittest discover -s scripts/tests` |
| `assets/corpus.jsonl` | 25 labeled byte-window excerpts (sanitized mirror) |
| `references/corpus-README.md` | Corpus contents, rules, results, sanitization, threat model |
| `references/dual-run-prompt-template.md` | Mechanical contract for the unscaffolded dual-run reproducer |
| `references/baseline-results.json` | Latest pinned baseline receipt (a copy of one run's receipt from the data home) |

To list every hit and its byte offset, with `out/` as the first-party path prefix:

```sh
python3 scripts/asar-index.py count app.asar --first-party out/ --offsets -- needle
```

For single-line audit needles, `n` counts non-overlapping raw byte
matches as the dual-run reproducer does. Use the file rows for
attribution. A hit in the header or spanning files is `unattributed`,
not app or vendor code. If multiple files share
the same payload, each path gets a row, but the offset counts once in
`n`. The hit is first party if any of those paths matches the prefix.
Links inside the archive have no separate payload. Without `--offsets`,
the summary shows up to 12 file paths.

## Coverage ledger (since 1.4.0)

Each audit round appends one validated JSONL line to the app's ledger file
(`<root>/apps/<app>/ledger.jsonl` in the data home): validation level
(dual-run / solo / multi-agent / carryover with source round), per-class
coverage with staleness dates (`evidence`, `carryover:<round_date>`, `n/a`),
and per-window Jev outcomes with the gate rule that decided them. A Jev
window's `rule` is one of four values: `below-threshold` (the confidence
was under the threshold), `pipeline-benign-regardless` (a pipeline-shaped
window read as another class, escalated whatever the confidence; the name
predates the 1.3.0 gate), `confirm-band-lowered` (the confirm-band
re-score lowered the confidence), and `backfill` (the outcome was recorded
after the round, not taken from a run).
`scripts/ledger-check.py <root>/apps/<app>/ledger.jsonl` enum-locks this
schema at round close; a round whose ledger line fails the check is not
closed. Coverage tables in the app guide are generated from the ledger and
are build artifacts: regenerate, never hand-edit.
`scripts/generate-coverage-table.py <root>/apps/<app>/ledger.jsonl --in-place <root>/apps/<app>/guide.md`
does it in place. It replaces the block from the marker line to the legend
line and changes nothing else in the guide. A guide without exactly one
marker line and one legend line, in that order, is refused and left
untouched. The ledger is the only hand-written record; a class without a
ledger line is a class not audited.

## Context-triage accelerator: history and results

The context-triage layer was adopted on 2026-10-02 as an **optional,
advisory** Phase-2 accelerator. Payoff: the false-positive attribution
grind disappears — the baseline auto-resolved about 19 of 24 contexts,
absorbing the ~6–8 extraction round-trips and ~15–30K main-thread
tokens a real audit spends on noise, at about $0.002 per audit.

Measured baselines (jev-latest is a moving alias; each receipt pins the
resolved version in its rows):

| Date | Model | Scored | Raw accuracy | Mean conf (correct) | Mean conf (wrong) | Pipeline false-clears |
|---|---|---|---|---|---|---|
| 2026-10-02 | jev-1.13.0 | 24/24 | 0.79 | 0.866 | 0.588 | 0 |
| 2026-10-23 | jev-1.14.0 | 25/25 | 0.80 | 0.82 | 0.698 | 1 (escalated) |
| 2026-11-02 | jev-1.14.0 | 25/25 | 0.80 | 0.816 | 0.666 | 1 (escalated) |

The 2026-10-23 false-clear is `zcode-route-vocab` scoring `benign-vendored`
at 0.28. What actually escalated it was the confidence threshold
(0.28 < 0.75); the regardless-of-confidence rule was a backstop that never
fired, a distinction that matters once drift pushes such reads upward. The
2026-10-23 re-run held accuracy
but narrowed the correct/wrong
confidence spread, so calibration is treated as **drifting**: re-run
`context-triage.py baseline` on every model update. The ≥0.75
auto-resolve threshold is model-specific and applies only to
jev-latest until re-measured.

The 2026-11-02 runs (two single-shot pre-refactor runs plus the pinned run
from the 1.2.0 harness) held accuracy at 0.80 on the same misclassification
set, and the jev-1.14.0 alias did not move. Identical single-shot runs
differed in confidence on 15/25 items (drift 0.03–0.11) and two items
crossed the 0.75 line without changing class, so single-shot auto-resolve
has a live boundary band: `contexts` now re-scores once inside 0.70–0.80
and keeps the lower-confidence answer, and `baseline --reps N` scores with
majority prediction and the median of its confidences. The stable hard
cases are documented in the corpus results.

Harness 1.3.0 (2026-11-09) broadened the pipeline rule: a pipeline-shaped
context now escalates on any read other than `pipeline-indicator`, at any
confidence. The trigger was a near-miss in the other direction: a real
pipeline positive (`syn-capture-stage`) read as `feature-wired` at
0.61–0.71 across the 2026-10-26 and 2026-11-02 runs, under the line but by
a margin smaller than the measured drift. The same release escalates on a
confirm-band class flip, warns on stderr when a row omits
`pipeline_shaped`, refuses `--out` inside the skill directory, and
rejects malformed input rows before any receipt is written.

Why advisory only: the model produced a 0.95-confidence error on its
own baseline (a sample-env placeholder DSN read as live telemetry),
and the vendor documents that `state` is not treated as hostile —
injected instructions can move the answer — while audit inputs come
from potentially hostile binaries. Jev never issues the verdict and
never replaces the dual-run cross-validation on public verdicts.

Adversarial-sample testing has not been done yet and is tracked as
follow-up. Full corpus details, sanitization notice, and per-context
results: [`references/corpus-README.md`](references/corpus-README.md)
and `references/baseline-results.json`.

## Operational caveats

- `codesign --verify --deep --strict` and `spctl` can be sandbox-blocked
  in some agent sessions. Record the gap in the round receipt and carry
  the last passing check forward with its date.
- Accelerator egress to api.typesafe.ai varies by session. `probe` settles
  it with one unauthenticated request before a scored run.
- Without `TYPESAFE_API_KEY`, `baseline` and `contexts` exit with status 2
  and print `SKIP_REASON=TYPESAFE_API_KEY not set` before they read their
  input. A malformed input file or a bad output path surfaces only once
  the key is set.
- The 0.75 auto-resolve threshold rides a moving model alias. Re-run
  `baseline` on every model update; receipts pin the resolved version.
- Audit needles must match document language. The 2026-11-12
  privacy-policy check false-negatived on English keywords against a
  Chinese-language policy; search in the vendor's language.

## Migrating from 1.5.0 or earlier

1. Move each app's receipts into `apps/<app>/evidence/` and its threads
   file to `apps/<app>/threads.jsonl`. Version 1.5.0 kept them in the
   root-level `evidence/` and `state/` directories.
2. Copy each app's ledger out of the documentation repository into
   `apps/<app>/ledger.jsonl`, then validate it with
   `scripts/ledger-check.py`.
3. Rewrite references inside these files so that they are relative to the
   root.
4. Rebuild `apps/<app>/guide.md` from the old guide, keeping only
   app-general content. The old guide becomes a pointer page and keeps its
   file name, so links to it still resolve.
5. Regenerate the coverage table from the moved ledger.

## Versions

- 1.7.0: inventory every native module, including nested helpers, and include those files in public dual-run verification. C1 covers renderer capture, embedded browser permissions, and loose or unpacked code alongside native capture APIs and plist usage descriptions. C5 covers code copied out of the bundle to run. C7 records installation and activation triggers separately. Track when a full round is due and refresh evidence before carrying over a class with expanded scope. `scripts/asar-index.py` separates raw counts from file attribution and can list every hit offset.
- 1.6.1: `baseline` opens its receipt before scoring, so a destination that cannot be written is refused with a reason and no API call is spent. `generate-coverage-table.py` gains `--in-place`, which splices the table into a guide. The no-key exit and the four Jev `rule` values are documented.
- 1.6.0: one data home for everything a round writes, in an app-first layout (`apps/<app>/guide.md`, `ledger.jsonl`, `threads.jsonl`, `notes/`, `evidence/`) that honors `XDG_DATA_HOME` and `%LOCALAPPDATA%`. `guide.md` is app-general and never accumulates per-round narrative. `context-triage.py` writes default receipts to `<root>/baseline/` and `<root>/triage/` instead of the working directory.
- 1.5.0: persistence moves out of `~/.cache` to XDG data home — evidence under `~/.local/share/agent-skills/auditing-agent-harnesses/evidence/<app>/`, plus a harness-neutral open-threads state file (current-state semantics; ledger and receipts stay append-only). Phase 1 now re-enumerates state/data directories on every version jump, and regression receipts require a context sample for every changed needle count.
- 1.4.0 (#145): coverage ledger, `ledger-check.py` round-close check, coverage-table generator.
- 1.3.1 (#143): `pipeline_shaped` on every synthetic pipeline row; offline regression tests.
- 1.3.0 (#132): broadened pipeline gate (any non-pipeline read escalates regardless of confidence), confirm-band class-flip escalation, stricter receipts and input rows.
- 1.2.1 (#128, #130): dual-run template counts positions, not lines; corrected the Local Network worked example.
- 1.2.0 (#115): probe mode, `TYPESAFE_MODEL` override, confirm-band re-scoring, dual-run prompt template, durable forensics-log convention.
- 1.1.0 (#100): harness and corpus packaged into the skill; portable provenance and `metadata.version`.
- 1.0.0: coverage-contract phases and the advisory context-triage baseline ([docs/research-002](https://github.com/shrwnsan/agents/blob/main/docs/research-002-context-triage-baseline.md)).
