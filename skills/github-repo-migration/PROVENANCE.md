# Provenance

- **Skill:** github-repo-migration v0.3.0 (renamed from `git-fork-migration` v0.1.0 — the mechanics cover any repo relocation, not just forks)
- **Origin:** native (authored in-house, shrwnsan)
- **First authored:** 2026-11-13 (fork-migration spike after the misdirected-API-call lesson)
- **Renamed + hardening pass:** 2026-11-15
- **Validated live:** tranche 3, 2026-11-15 — 5 quiet-mirror forks re-forked onto a target machine account, 5/5 identity-verified (`full_name` + `parent.full_name` per repo). The same run verified the Node ≥24 proxy gotcha documented in SKILL.md rule 1: the bundled script's identity gate refused a run where the runtime still routed through a credential-injecting proxy, before any fork call was made. That gate behavior is the tested enforcement point, not a design claim.
- **0.3.0 (2026-12-07):** added `--preflight` to the bundled script: the same identity gate, then GET requests only (no POST, no state file). No new egress: it calls `api.github.com` like the fork path. The author's live check (PR #193, first revision) covered one upstream repo and a mismatched-target refusal at the identity gate. The final revision was exercised with a stubbed `fetch` only (identity mismatch, name collisions, 403/404 and network failures, malformed parents, unchanged fork path), not against the live API.
- **Secrets contract:** the PAT is never in this repo. Config/state files hold account names and counters only; tokens come from the configured secret source at run time (`GFM_TOKEN`).
- **Pins:** no external dependencies (Node ≥18 stdlib only); GitHub REST API version pinned `2022-11-28` in the script headers.
