# Guide 058 — The Mux Factory

A software factory run treats a terminal multiplexer (Rex, herdr, tmux —
the pattern is mux-agnostic; the bundled tool speaks Rex) as the factory
floor: one orchestrator agent, panes called lanes formed to fit the task,
and gates between stages. This guide covers the layout, the helper tool,
the run manifest, and the rules that keep the output trustworthy.

## Lanes and layout

Lanes are not one shape. They form depending on the task at hand — a
docs-only run needs fewer and different lanes than a code change. Every
run keeps a minimum set:

1. **builder** — an agent pane that drafts the change.
2. **verify** — a deterministic shell lane that checks the artifact: the
   doc-name checker (`scripts/doc-name-check-cli.mjs`), length limits, and
   marker greps (`TODO:`/`FIXME:` at line start — the word "TODOs" in
   prose is not a marker).
3. **review** — a fresh agent session, never the builder, that reviews the
   diff and returns approve or issues. Independence comes from fresh
   context, not from a different model.
4. **logs** — a passive `tail -f` of the run log.

and one orchestrator agent that emits the manifest, spawns the lanes, and
drives the gates. Beyond the minimum, add lanes as the task demands — a
design lane for UI work, a second builder for independent pieces, a
screenshot lane where visual output needs eyes.

Builders can be multiple per team: independent pieces of work each get
their own builder pane and, safest, their own worktree and branch — one
builder per tree, so two builders never write the same files.

When resources pinch, drop lanes in this order: logs first — a passive
watch window that feeds nothing, so it is droppable — then extra builders.
Verify and review are non-negotiable: they are the gates, and dropping
them is how dark factories die. For different reasons — verify because it
is cheap to keep (a green-or-red oracle), review because it is essential
despite being expensive (judgment does not scale). The
orchestrator is structural, since it is what enforces the gates at all.

The orchestrator pane is the anchor: it stays leftmost, peer lanes
(builder, review) spawn to its right, support lanes (verify, logs) spawn
below it, and the left edge stays empty. Direction encodes role, so a
session's shape reads as its structure.

```mermaid
flowchart LR
    HUMAN(["human — manifest veto, merge decision"]) --> FOREMAN
    subgraph team ["one team (one mux session)"]
        direction LR
        FOREMAN["orchestrator (anchor, leftmost)"]
        BUILDER["builder (peer, right)"]
        REVIEW["review (peer, right)"]
        VERIFY["verify (support, below)"]
        LOGS["logs (support, below)"]
        FOREMAN --> BUILDER
        FOREMAN --> REVIEW
        FOREMAN --> VERIFY
        FOREMAN --> LOGS
    end
```

Arrows are the orchestrator's guarded sends (`mux-factory tell`).

## The helper tool

`recipes/mux-factory/scripts/mux-factory` wraps the Rex CLI with the guards an agent driver
needs. Run it from inside a Rex pane; it refuses otherwise:

- `mux-factory check` — verifies this shell is a live Rex pane
  (REX_BLOCK, TERM_PROGRAM, whoami cross-check).
- `mux-factory lanes` — lists panes with labels and block ids.
- `mux-factory state LANE` — program status of a lane.
- `mux-factory tell LANE TEXT...` — guarded send; refuses while the lane
  is working, `--force` overrides.
- `mux-factory wait LANE [TIMEOUT]` — blocks until the lane stops
  working; timeout exits 4.

Every target is scoped to the invoking session, and ambiguous labels are
rejected rather than guessed.

## The run manifest

Before spawning anything, the orchestrator emits `run-manifest.yaml`: the
run id, the task, a risk class, the workspace (worktree and branch), each
lane's harness and role, and the gates. The manifest is the run's
contract — and the pre-spawn gate is a real pause: nothing spawns until a
human has seen the manifest and approved or vetoed it.

Two more gates follow. The verify lane must pass before review is
dispatched, and the review lane must return approve before anything is
committed. Merging is always a human decision.

The gates earn their place. Across seven exercise runs, the review lane
found three real defects, a cross-session targeting hole, and a dangling
cross-reference in work that was fully green — tests passed, everything
looked shippable. The verify lane caught its own naive checks twice.
Neither gate has ever fired without cause; the temptation to skip them is
the failure mode they exist for.

## Parallel teams

Teams run in parallel: each is its own mux session with its own
orchestrator, builder, reviewer, verify, and logs — its own worktree and
branch. Isolation is accident-resistant and tool-verified, not absolute:
there is no CLI path that moves a pane across sessions, session membership
held stable across a week and a two-team run, and the tool rejects every
target outside the invoking session — so one team's orchestrator cannot
send into another team's panes, and one worktree per team means no two
builders ever write the same tree. A deliberate cross-session send (raw
`rex send -s`) is a coordinator move, not a lane capability. The gates
stay per team; the human remains the only cross-team decision point,
deciding which branches land.

Tabs (windows) are presentation only. Window membership is CLI-mutable
(`rex block move` re-homes a pane across windows in one command), so a
tab carries no isolation guarantee — moving a tab breaks the visual
convention, never the boundary. Teams may organize tabs inside their
session however they like; the boundary is the session, verified by the
tool.

Governance between teams is layered, not human-only: mechanical checks run
first and automatically — merge conflicts, shared contracts, integration
CI — and a human adjudicates only what they cannot: semantic conflicts of
intent, landing order, trade-offs. An agent may judge against a rubric; it
may not judge between intents.

```mermaid
flowchart TB
    HUMAN(["human — cross-team decisions only"])
    subgraph T1 ["team 1 (own mux session + worktree)"]
        O1["orchestrator"] --- L1["builder · verify · review · logs"]
    end
    subgraph T2 ["team 2 (own mux session + worktree)"]
        O2["orchestrator"] --- L2["builder · verify · review · logs"]
    end
    T1 -- branches --> MERGE{{"mechanical checks:<br/>merge conflicts · contracts · CI"}}
    T2 -- branches --> MERGE
    MERGE -- pass --> HUMAN
    MERGE -- "intent conflict" --> HUMAN
```

Scaling has two hard limits: the machine (panes, memory, CPU — a lane that
is mostly idle is cheap, a working agent is not) and inference endpoints
(provider connections and rate limits, one endpoint shared by several
working lanes throttles all of them). Session count is comfortable at
two or three and unmeasured beyond — each session is another set of
PTYs and buffers on the multiplexer server. Teams beyond any of these
limits queue rather than run degraded: start fewer teams, not smaller
gates.

## Rules that hold the line

The human says what to build and whether it lands; the agent runs
everything between. Lanes write only inside the directory they were
spawned in — the orchestrator carries files across worktrees, and a lane
cannot hand work over through shared temp directories, because each
sandboxed lane sees its own. Paths use `~/` in prose and `$HOME` in
scripts and machine-consumed YAML. Run artifacts (manifests, logs) stay
uncommitted; a run id of the form `<task-name>-YYYY-MM-DD` ties a
manifest and its log together.
