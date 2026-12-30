# Team lifecycle in mux factories

Research notes on how teams in the mux factory pattern are born, finish, and hand work over. The guide covers lanes and gates in detail but says little about what a team's end looks like.

Date: 2026-04-13
Sources: recipes/mux-factory (Guide 058), docs/ref-003-agent-pr-review-framework.md

## Finding: the PR is the team's terminal state

A team is done when its change is packaged as a pull request opened for review — not when the code compiles or the verify lane is green. Opening the PR is the handoff boundary: before it, the team owns the work; after it, the PR owns the work.

Lanes close at PR-open, not at merge. Builder, verify, review, and support lanes are wound down once the diff is opened for review, because a team sitting open past its deliverable burns panes and inference budget without adding gates — review-after-open belongs to whoever reads the PR, not to the originating team. Merging stays a human decision made outside the team, consistent with the guide's rule that merge is never a lane capability.

One caveat: mid-run iterations are the exception to closing lanes. Lanes stay open while verify/review rounds are still in flight, and close only when the PR is opened. Closing early would tear down rounds the team still owes before its deliverable exists.

Fix-up rounds are new teams, not resumed ones. When PR feedback arrives, the response is a fresh team — fresh builder context, fresh verify, fresh review — that treats the reviewer's comments as ground truth, the same way a review lane treats the diff as ground truth rather than the builder's intent. Reusing the original team would carry the anchor-on-intent failure mode the guide warns about: the builder that wrote the code is the least able to see what the comments are actually pointing at. Fresh context is the guide's stated source of review independence, and it applies equally on the fix-up side.

## Implications for the recipe

- Define team completion explicitly: PR opened for review is the finish line; add it to the manifest's gates.
- Specify lane teardown at PR-open as a lifecycle rule, alongside the existing resource-drop order.
- State the fix-up rule: feedback-driven work spawns a fresh team with PR comments as its input contract.
