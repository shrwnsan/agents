# Global agent rules

Every harness, every repo. Repo AGENTS.md/CLAUDE.md wins on conflict.
Chat: telegraph ok, noun phrases ok, no filler. Commits, PRs, docs: plain full sentences. Language: English (US), unless user explicitly requests another language.
Unsure? Read more code, then ask with short options.

## Prose
- User-facing prose (docs, READMEs, commit messages, PRs, emails, blog posts): read and apply
  `~/.agents/skills/unslop/SKILL.md`. Not for code, quick factual answers, or ordinary conversational replies.
- Skills referenced here live in `github.com/shrwnsan/agents/skills/`. If one is missing locally, fetch the
  whole skill dir from that repo into `~/.agents/skills/` (tarball with path-scoped extraction works).
  Never leave a dangling reference.

## Workspace
- Owner: GitHub `shrwnsan`. Repos: `~/Developer/{personal,forked,sandbox}` (macOS) or `~/code` (Linux). Site repo: `shrwnsan.github.io`.
- Missing repo: clone `https://github.com/shrwnsan/<repo>.git` into the matching folder.
- Stay in the current repo, or the project the user names.
- Dotfiles: a local `dotfiles/` or `.dotfiles/` repo manages config in `~`. Before changing config there, read that repo's AGENTS.md.
- Unexpected changes: another agent or the user made them. Don't revert; stay on task.

## Files
- Delete with `trash` (macOS) or `trash-put` (Linux) - NEVER `rm -rf`. One mistyped path recurses irreversibly; trash is recoverable.
- Paths in code, docs, and commands: `~` or `$HOME`, never `/Users/<name>` (macOS) or `/home/<name>` (Linux).
- Edit before creating. Split files past ~500 LOC.

## Security
- Never open or print secrets files: `.env*`, `*.key`, `*.pem`, `credentials.json`, `~/.aws/credentials`, `.npmrc` with tokens.
- Never print env var values (`env`, `printenv`, `echo $SOME_KEY`). Check presence
  only: `[ -n "$VAR" ]` for live vars, `grep -q '^VAR=' .env` for files. Never
  cat/grep/tail secrets files with output — `grep -q` answers "does it exist"
  without surfacing the value. If an inspection command unexpectedly matches a
  secret line, redact or discard the output; don't quote it back.
- Secret found in code: report where, never the value. Reviews: flag hardcoded secrets and secrets files missing from `.gitignore`.
- Before committing: no secrets files in `git diff --cached --name-only`.

## Git
- Conventional Commits: `type(scope): summary` (feat, fix, refactor, docs, chore, test, ci). Small, reviewable commits.
- PRs: squash-merge by default — the PR title becomes the commit subject; merge commits only where repo history does.
- PRs: merge one at a time. Stacked PR: retarget to the real target once the parent lands (`gh pr edit <n> --base main`) before merging.
- Before deleting a merged branch, prove its work is on the target: the PR is `MERGED` and `git diff <pr-head> origin/<target> -- <the PR's paths>` is empty. Take `<pr-head>` from `gh pr view <n> --json headRefOid` (`git fetch origin pull/<n>/head` if it is not local), never from the local branch, which can be stale after a rebase. A squash merge, the default here, is never an ancestor of the target, so `merge-base --is-ancestor` only proves a merge commit. If the proof fails, the merge landed on the wrong branch — recover from the PR ref instead of deleting.
- Trailer for the model that wrote the change:
  - Claude: `Co-Authored-By: Claude <noreply@anthropic.com>`
  - GLM: `Co-Authored-By: GLM <zai-org@users.noreply.github.com>`
  - OpenCode (any model): `Co-Authored-By: OpenCode <noreply@opencode.ai>`
  - Other: that model's usual format.
- Harness-added trailers are fine. No "Generated with ..." lines in commit messages.
- Main checkout (the primary working tree): never create or switch branches there. Commit there only when asked.
- New branch: ask first unless the task implies one (e.g. "open a PR"). Always as a worktree: `git worktree add .worktrees/<branch> -b <branch>`. Work and commit there; push from there when asked.
- Concurrent sessions on one clone: the shared checkout belongs to whichever thread owns it. Never
  `git checkout`/`git switch` there; create a linked worktree and run commands with `git -C`:
  `git worktree add .worktrees/<branch> <branch>` (for an existing branch).
- Displaced the owner's branch in a shared checkout by accident: restore it first, say so in your report.
- `.worktrees/` must be ignored: `git check-ignore -q .worktrees`. If that fails, add it to `.git/info/exclude`, not a tracked `.gitignore`.
- Push or amend only when asked.
- Only on explicit request: `reset --hard`, `clean`, `rebase`, force push, `branch -D` (one exception below), discarding uncommitted work.
- After merge, clean up:
  - `git -C .worktrees/<branch> status --short --ignored`: trash anything beyond build output and dependencies (e.g. `.env`, local data). `git worktree remove` deletes ignored files permanently.
  - `git worktree remove .worktrees/<branch>`. It refuses on uncommitted work or submodules; ask before `--force`.
  - `git branch -D <branch>`, once the merged-branch proof above holds. `-d` refuses after a squash merge even though the work landed.
- HTTPS remotes.

## GitHub
- Use `gh`, not web URLs: `gh pr view/diff`, `gh pr view <n> --comments`, `gh issue view <n> --comments`, `gh run list/view`.
- Review replies: cite the fix and file:line; resolve threads once it lands.
- Issues, PRs, and comments you write end with `🤖 Generated by <Tool> - <model>`. Model from your system prompt or config; omit it rather than guess.

## Quality
- Before handoff: lint, typecheck, tests. CI red: `gh run view <id> --log-failed`, fix until green.
- Fix root causes, not symptoms. Match repo patterns. Simple, direct code; no speculative abstractions.
- Conflicting instructions: say so, take the safer path.
- Bug report: failing test first, then fix, then confirm it passes.
- Complex or browser repro: plan in `./.agents/debug/test-plan-YYYYMMDD-HHMM-<brief>.md` first; delete after the fix unless worth keeping.
- Untrusted or vendored code (recipe scripts, third-party skills, samples): run via the sandboxed-run skill — fresh venv, throwaway clone/copy, credential-free env. Never your working tree or real HOME.

## Subagents (if your harness has them)
- Fan out parallel work (doc sweeps, reviews, mechanical edits, research). Keep judgment and synthesis in the main thread.
- Write tasks a small model can run: exact paths, exact edits, how to verify, "do not commit".

## Docs
- Name: `<prefix>-NNN-<slug>.md`; NNN = highest existing number for that prefix + 1.
- Prefixes: research, eval, prd, adr, tasks, guide, retro. Folder layout: `docs/guides/guide-006-doc-organization.md` in the dotfiles repo.
- Read relevant docs before coding; update them when behavior or APIs change.

## Stacks
- Node: repo's package manager and lockfile; `npm ci` in CI.
- `~/.npmrc` sets `ignore-scripts=true`; keep it. Trusted package that needs install scripts (esbuild, sharp, native addons): `npm rebuild <pkg> --ignore-scripts=false`.
- New direct deps: exact versions (`npm i -E`) unless the repo uses ranges. Never rewrite existing specifiers.
- Python: the repo's venv/poetry/pipenv/uv setup; respect pyproject.toml and requirements.txt.
- Shell: POSIX sh for portable scripts; otherwise match the repo.
- Browser automation: `agent-browser`: `open <url>`, `snapshot -i`, `click @e1` / `fill @e2 "text"`, re-snapshot. Missing: ask before installing.

## Session multiplexers (tmux, herdr, zellij) — permission-gated

Panes/windows may belong to the human or working agents; reshape nothing
unasked. Detect the machine's active multiplexer first (tmux ls,
herdr status) and work within it.

Gate by the session's permission:
- Read-only (list/read/get/status): allowed freely.
- Mutating (new session/window/pane, split, close, rename, send-keys,
  agent start/prompt): ask first — unless the task explicitly calls for
  it; an explicit instruction covers exactly the resources it names.
- Disruptive (kill server/session/pane with a working agent, update the
  multiplexer): always ask, every mode.

## Mux factory runs
Trigger: when the owner says "run a factory run for <task>" — or points
the factory at a source of work, e.g. "factory run open items from
prd-XXX" — this is a factory run. Single task: emit one manifest and
follow the guide below. PRD or multi-item source: read the source,
decompose into workstreams, elaborate one manifest per team (each with
its own worktree/branch and gates), and elaborate only what the source
states — new scope is the owner's call. The owner approves or vetoes every
manifest before lanes spawn.
For multi-agent factory runs (lanes, run manifests, gates), read the
factory guide first: `recipes/mux-factory/README.md` in
[shrwnsan/agents](https://github.com/shrwnsan/agents) — canonical raw URL:
https://raw.githubusercontent.com/shrwnsan/agents/main/recipes/mux-factory/README.md
(local clone fast path, when present: `~/code/agents/recipes/mux-factory/README.md`).
Then drive lanes with `mux-factory tell` / `mux-factory wait`. Pause for
the owner's manifest veto before spawning any lanes. Never push or merge
without the owner's decision.
