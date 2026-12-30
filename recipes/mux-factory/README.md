# Guide 058 — The Mux Factory

A software factory run treats a terminal multiplexer (Rex, herdr, tmux —
the pattern is mux-agnostic; the bundled tool speaks Rex) as the factory
floor: one orchestrator agent, panes called lanes formed to fit the task,
and gates between stages. The multiplexer maps as: session = project
scope, tab (window) = team, pane = lane. This guide covers the layout,
the helper tool, the run manifest, and the rules that keep the output
trustworthy.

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
   context, not from a different model. The author never reviews their own
   diff: authors anchor on intent ("does it do what I meant?"), reviewers
   on the artifact ("what does it actually say?") — and the parts the
   author is least sure about are exactly the parts worth reviewing.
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
    subgraph team ["one team (one tab)"]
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

Setup, anywhere: the pattern is mux-agnostic but the bundled tool speaks
the Rex CLI. Fetch this recipe from
[shrwnsan/agents](https://github.com/shrwnsan/agents/tree/main/recipes/mux-factory),
then either symlink `scripts/mux-factory` into `~/.local/bin/` or invoke it
by path. Run `mux-factory check` inside a Rex pane before anything else —
it refuses outside one.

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

Teams on the same project share the session, one tab per team; a team on
a different project — or one that must not share a floor — gets its own
session. One worktree and branch per team is the structural guarantee:
no two builders ever write the same tree. The gates stay per team —
each team's verify, review, and merge decisions are its own.
Send-isolation between teams
of one session is organizational — team-prefixed labels and the
coordinator — because windows are CLI-mutable (`rex block move` re-homes
a pane in one command; a tab carries no isolation guarantee; moving a
tab breaks the visual convention, never the boundary). Across sessions
the tool rejects every target outside the invoking session, and a
deliberate cross-session send (raw `rex send -s`) is a coordinator move,
not a lane capability. The human remains the only cross-team decision
point, deciding which branches land.

Governance between teams is layered, not human-only: mechanical checks run
first and automatically — merge conflicts, shared contracts, integration
CI — and a human adjudicates only what they cannot: semantic conflicts of
intent, landing order, trade-offs. An agent may judge against a rubric; it
may not judge between intents.

```mermaid
flowchart TB
    HUMAN(["human — cross-team decisions only"])
    subgraph S1 ["project session"]
        subgraph T1 ["team 1 (tab + worktree)"]
            O1["orchestrator"] --- L1["builder · verify · review · logs"]
        end
        subgraph T2 ["team 2 (tab + worktree)"]
            O2["orchestrator"] --- L2["builder · verify · review · logs"]
        end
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

Lane harnesses follow lane roles. Builder and review lanes run the
owner's standard agent config — skills, extensions — because they do
judgment work and its quality tools earn their tokens; verify and logs
stay vanilla, where any model or extension involvement is a bug. Pre-seed
consent gates and learned files before spawning lanes: a fresh pane that
stalls on a first-run dialog consumes its turn while reading as idle.
The foreman tab carries the fullest setup — it is where human attention
lives.

## Rules that hold the line

The human says what to build and whether it lands; the agent runs
everything between. Team done means the PR is open for review — the lanes
have served their purpose and get closed; merge is a human decision that
needs no panes. If review comes back with changes requested, spin up a
fresh team from the PR feedback rather than resuming closed lanes: fresh
context reads reviewer comments as ground truth instead of defending the
original reasoning. Never keep lanes across a review-waiting period; idle
panes drift from their labels and their state stops meaning anything.
Lanes write only inside the directory they were
spawned in — the orchestrator carries files across worktrees, and a lane
cannot hand work over through shared temp directories, because each
sandboxed lane sees its own. Paths use `~/` in prose and `$HOME` in
scripts and machine-consumed YAML. Run artifacts (manifests, logs) stay
uncommitted; a run id of the form `<task-name>-YYYY-MM-DD` ties a
manifest and its log together.

Wrap-up never closes the foreman/orchestrator pane — it hosts the running
orchestrator; end the session by ending the conversation, and leave pane
lifecycle to the owner.

Name every pane and window explicitly at spawn time (`--label`): tab
titles are a contested resource — the focused pane's program and the
shell's cwd rewrite them dynamically, and only explicit labels are
stable. A tab named after a worktree directory is a mislabel, not a
session.

Gate hygiene: before the first send to a freshly spawned lane, capture its
screen and confirm the expected program is actually running. Fresh panes
stall on first-run consent dialogs that consume the turn while the lane
reads as idle, and a re-purposed pane can masquerade as the lane you
meant — sending before verifying means your gated instructions land in
whoever occupies the pane.
