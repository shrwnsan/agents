# design-pegs

Aligned design-reference acquisition for coding agents. Before a frontend
build, derives the direction + platform from the brief, pulls real references
("pegs") from a curated source ladder, distills them into concrete build
constraints, and hands them to `frontend-design`. Real references before the
prompt is what separates "designed" from generic.

## Files

```
SKILL.md                        Agent-facing method (the ladder, rules, loop)
PROVENANCE.md                 Provenance: taste-skill vet + why not vendored
scripts/pegslog.py              Run telemetry: append / consult / aggregate (stdlib-only)
README.md                       This file
```

## The lane

1. Pin the peg brief (product, platform/device, direction, exemplars) — gaps are
   derived from product + audience, not asked.
2. Pick 3-4 sources matched to platform × direction (awwwards, Godly, Land-book,
   Siteinspire, Mobbin, Pageflows, typewolf, dark.design, seesaw, onepagelove, Refero and more). Consult the run log
   first — proven yields beat the static table.
3. Capture 8-15 pegs, each with a one-line steal-note.
4. Distill into constraints: palette roles, type pairing, motion vocabulary,
   layout skeleton, anti-patterns.
5. Hand the sheet to `frontend-design`; close with a slop-audit pass that names
   any unmet peg promises.

## Self-learning loop

Every pass appends one event to
`~/.local/share/agent-skills/design-pegs/events.jsonl` (`run` = outcome,
`veto` = operator taste correction — the highest-signal data). Replicated
findings and vetoes get promoted into SKILL.md's rules; the JSONL stays as
evidence. Event-driven only — no daemon, no cron.

```bash
python3 scripts/pegslog.py append '{"kind":"run", ...}'
python3 scripts/pegslog.py recent --lane desktop-web/editorial
python3 scripts/pegslog.py stats
```

## Provenance

Native skill (authored for this collection). Method inspired by the
reference-first thesis of [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill)
(MIT, vetted 2026-12 — see `PROVENANCE.md` for the full pass and
why it was borrowed-from rather than installed: Claude Code-native runtime
model, bundled 38MB assets, single house style vs per-project direction).

## License

MIT — see header in `SKILL.md`.
