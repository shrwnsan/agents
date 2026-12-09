# Skills

Each subdirectory is one skill in the [Agent Skills format](https://agentskills.io/specification). These rules apply to everything under `skills/`. [README.md](README.md) has the catalog, the reason each skill is here, and the rules for vetting a new one.

## Start here

Fetch `origin` before you branch. A stale clone of this repository has caused outdated work before. Branch from `origin/main` in a worktree. `global/AGENTS.md` has the git commands.

## Package format

The specification defines the format. These fields get checked here.

- `name` equals the directory name. It is at most 64 lowercase letters, digits, or hyphens, with no hyphen at either end.
- `description` is at most 1024 characters and states when to use the skill in its first sentence, because some listings cut it at 250.
- `metadata.version` is this repository's version of the skill. Set it on every skill.

Keep `SKILL.md` under 500 lines and move detail into `references/`. Link other files by path from the skill root, one level deep. A `reference/` folder in an existing skill keeps its name.

## Change a skill

1. Bump `metadata.version` in the same pull request when you change the `SKILL.md` body or anything in `scripts/`. Edits to frontmatter or to documentation files such as `references/` do not need a bump.
2. Update `PROVENANCE.md` in the same pull request, unless the change is a typo or metadata only.
   - For a skill authored here, add a dated line that says what changed and what you verified. If the skill has no `PROVENANCE.md`, create it and open with the line `Authored natively for this repo.`
   - For a skill vendored from a third party, a fix belongs upstream. If you change it here, record the change under "Local changes vs upstream". A new pin replaces the recorded commit.
   - For a skill synced from a repository we own, make the fix in that repository. It syncs here on its own.
3. Run the quality gate from the repository root before you open the pull request.

   ```bash
   python3 skills/skill-quality-gate/scripts/check_structure.py skills/<name>
   python3 skills/skill-quality-gate/scripts/check_frontmatter.py skills/<name>
   python3 skills/skill-quality-gate/scripts/run_dry_run.py skills/<name> --brief-only
   python3 skills/skill-quality-gate/scripts/check_version_bump.py . --base origin/main
   ```

The gate treats a skill as vendored when its `PROVENANCE.md` declares an external origin, for example "Vendored from" or a `**Source:**` header. Do not use those phrases in the file of a skill authored here.

## This repository is public

Leave hostnames, IP addresses, account names, and private project names out of every file, including `PROVENANCE.md`, examples, and comments. Never commit a secret. `global/AGENTS.md` has the rest of the security rules.

## Pull requests

Use Conventional Commits and one pull request per skill. `global/AGENTS.md` has the merge rules. README.md says what to record when you reject a candidate.
