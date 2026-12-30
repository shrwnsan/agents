# Foreman run-manifest format

The foreman reads a run manifest before it spawns any lane agents. The manifest is a single YAML file that describes what will run, where, and under which gates. Write it, get it approved, then let the foreman execute it.

## Required fields

A manifest must contain all six fields. The foreman rejects a manifest that is missing any of them.

- `run`: a unique identifier for this run, for example `run-2026-014`. Use it in log filenames and status reports so results stay traceable.
- `task`: a plain-sentence description of the work. One paragraph is enough. State the goal, not the steps.
- `risk_class`: one of `low`, `medium`, or `high`. Declare the highest risk the run could reach. A `high` run gets stricter gates (see below).
- `workspace`: the repo-relative directory the foreman operates in, for example `services/billing`. Use `.` for the repo root. Never use absolute paths.
- `lanes`: the list of parallel agents to spawn. Each lane has a `name` and a bounded `scope` so lanes never edit the same files.
- `gates`: the ordered list of checkpoints the run must pass before it is done. Keep the order fixed; do not reorder or remove gates to speed up a run.

Example:

```yaml
run: run-2026-014
task: Split the billing retry logic into its own module and update call sites.
risk_class: medium
workspace: services/billing
lanes:
  - name: extract
    scope: services/billing/retry.py
  - name: callers
    scope: services/billing/jobs/
gates:
  - verify
  - review
  - merge
```

## Pre-spawn human veto pause

Before the foreman spawns any lane agent, it prints the resolved manifest and pauses for a human decision. The run starts only after an explicit approval. A veto or a timeout cancels the run with no agents spawned, so a bad manifest never reaches a workspace. Use this pause to check the `risk_class`, the lane scopes, and the gate list one last time.

## Gate order

Gates run in a fixed order and each gate must pass before the next one starts.

1. Verify before review. The `verify` gate runs tests and linters first. Nothing goes to review until the workspace is green, so reviewers never read broken code.
2. Review before commit. The `review` gate runs after verification passes. Changes are reviewed as a whole before anything is committed, not patched afterward.
3. Human merge. The `merge` gate is a human action, always last. A person performs or approves the merge; the foreman never merges on its own.

For `high` risk runs, all three gates still apply, and the pre-spawn pause additionally requires approval from the run owner, not just any operator.
