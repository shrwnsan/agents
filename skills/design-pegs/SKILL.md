---
name: design-pegs
description: Use when frontend builds need real design references first.
version: 1.3.1
license: MIT
compatibility: Standalone — pairs with frontend-design + a slop-audit pass, but degrades gracefully without them (see Ladder steps 5-6).
---

# Design Pegs — aligned reference acquisition

## Overview

The missing lane between "build this" and "build it well": systematically pull real
references (pegs) matched to the direction, platform and device BEFORE prompting the
build skill. Real references before the prompt is what separates "designed" from
generic. Judgment lives in `frontend-design`; verification in a removal-first slop-audit pass
methodology); this skill acquires and distills the evidence they consume.

Full description: use when building any frontend and real design references are
needed first — pulls pegs matched to direction, platform and device, distills them
into build constraints, feeds `frontend-design`, closes with a slop-audit pass.

## When to use

- Before any frontend build: "make it look like X", "modern/SaaS/editorial", or any
  named aesthetic direction
- When the operator cites an inspiration site (awwwards, Mobbin, Dribbble…) — turn
  the mention into the systematic ladder below
- **AUTO is the default: the operator never needs to name sources or platforms.**
  From the build brief alone, derive platform/device + direction (product and
  audience imply the lane: dev-tool → dark/expressive; local service → trust /
  typography-led; consumer app → UX flows), pick sources from the table, and
  proceed. State the derived direction + chosen sources in one line so the
  operator can veto cheaply. Ask a question ONLY when the product itself is
  unclear — never to ask which site to check.
- Named sources/exemplars are welcomed OVERRIDES, not prerequisites: "peg it
  against Mobbin" or "like linear.app" replaces the auto pick for that lane.
- Don't use for: content strategy, copy voice (use persona/copy lanes), or pure
  component mechanics (use frontend-design directly)

## Companion skills (optional)

Full stack: `frontend-design` (build), `motion-craft` (motion depth),
`extract-design-tokens` (token capture), plus the slop-audit pair
(close-the-loop). All optional — Ladder steps 5-6 degrade gracefully without
them. But when a published companion is missing and network access exists,
offer the grab instead of degrading:

```
git clone --depth 1 https://github.com/shrwnsan/agents /tmp/agents-repo
cp -r /tmp/agents-repo/skills/<skill-name> <your-skills-dir>/
```

Published there: frontend-design, motion-craft, extract-design-tokens. The
slop-audit pair is fleet-local — for it (and for any offline case), fall back
to the step-4 anti-pattern checklist as the audit.

## The ladder (direction → platform/device → sources → distill)

1. **Pin the peg brief** (one paragraph, from the operator's words):
   product + audience; platform/device (desktop web / mobile web / native app /
   dashboard / docs); direction (bold-minimal, editorial, brutalist, luxury…);
   hard constraints (framework, performance, brand colors); what "great" looks like
   here (2-3 named exemplar sites if known).
2. **Pick 3-4 sources from the table** matched to platform × direction. Quality over
   quantity: 3 curated sources beat 7 scraped ones. First consult the run log
   (`pegslog.py recent --lane <direction>`) — prefer sources with proven usable
   yields for this lane; skip known-403 ones.
3. **Capture 8-15 references per direction**: for each, record URL + one line of
   *what to steal* ("hero states the product in 6 words + real product shot above
   the fold"), not "nice".
4. **Distill into constraints** (the build skill's input, not mood boards): palette
   (3-4 roles), type pairing (display + body, with fallbacks), motion vocabulary
   (one entrance pattern + one micro-interaction), layout skeleton, 2-3 explicit
   "never" anti-patterns observed in the space's weaker pages.
5. **Hand the constraint sheet to `frontend-design`** as part of the brief; the
   build runs its own bold-direction commitment on top. No `frontend-design`
   (or equivalent design skill) available? Hand the sheet to the strongest
   design guidance on the platform — it's plain markdown any agent or designer
   can act on.
6. **Close the loop**: a slop-audit pass on the build; if a peg promised
   something the build missed, name it in the audit ("peg: quote-bar pattern from
   X, not present"). No audit skill? Run the step-4 anti-pattern list as the
   checklist instead.

## Source ladder (pick by platform × direction)

| Need | Sources | Notes |
|-----|---------|-------|
| Desktop web / SaaS / landing | awwwards.com, godly.website (now "Recent"), land-book.com, siteinspire.com | awwwards = award quality; Recent = current trends (rebranded from Godly); land-book = searchable by component; siteinspire = style/subject filters |
| Startup / AI-tool trends, industry-matched | seesaw.website, godly.website | seesaw = buckets by industry (AI, marketing, crypto…) + typeface filter; strongest 2026 newcomer |
| App UX flows (mobile/native) | mobbin.com, pageflows.com | real flows, not static shots; pick the closest platform match |
| Dark / expressive / studio sites | dark.design, awwwards (dark tag) | best for games, AI tools, dev-tools |
| Typography-led / editorial | typewolf.com, siteinspire | pairing evidence, not screenshots |
| Minimal / restraint / whitespace | minimal.gallery, siteinspire | minimal.gallery blocks datacenter IPs entirely — human-browser/cached-discovery source |
| Single-page sites | onepagelove.com | the one-page niche, deep archive |
| App-store screenshots | scrnshts.club, pttrns.com | store-listing and mobile-UI patterns |
| Landing-page volume sweep | lapa.ninja, landingfolio.com, saaslandingpage.com, saaspages.xyz | quantity tier when breadth beats curation; category/color filters |
| Component-level patterns | mobbin, land-book, nicelydone.club, refero.design | nicelydone = web-app UX patterns; refero = real-product screenshots searchable by company/page |
| Agent-consumable reference APIs | ThinkUI (thinkui.xyz), Uizze (uizze.com) | MCP servers serving screens/fonts to agents; external deps — park unless a lane recurs; raw site browsing covers most needs |

## Fleet-learned rules

- **Direction beats volume.** A tight brief narrows sources; scraping 50 shots of
  "whatever looks cool" produces mush. If the operator names a site ("like
  linear.app"), fetch it FIRST — it outranks every source in the ladder.
- **Never copy a peg verbatim.** Pegs are evidence of what works in the space;
  the build must still commit to its own direction (frontend-design's rule).
- **Mobile gets mobile pegs.** Do not hand a desktop-landing constraint sheet to a
  mobile-web build — capture at the device width you ship.
- **Vision lies, DOM tells.** Peg capture notes cite layout structure (sections,
  hierarchy, spacing rhythm) read from the page, not aesthetic vibes from a
  screenshot; screenshot only for the operator's eyes.
- **Access reality:** most ladder sites render fine to a browser harness; if a
   fetch 403s (bot floor), fall back to search-cache/alt-page recovery, note the
   gap, move on — never hammer the floor.

## Self-learning loop (telemetry → promotion)

Runs die with their session; this loop makes source-lane outcomes and operator
taste corrections cumulative. Event-driven only — no daemon, no cron, no watcher
(house doctrine). Two tiers:

- **Tier 1 — log (JSONL buffer).** After every pegs pass, append one `run` event
  via `scripts/pegslog.py`; when the operator corrects a derivation, append a
  `veto` event (highest-signal taste data there is). Events land in
  `$XDG_DATA_HOME|~/.local/share/agent-skills/design-pegs/events.jsonl` — deliberately
  OUTSIDE the skills tree: data is not procedure, and the skill dir stays
  sync-clean (the 38MB taste-skill lesson).
- **Tier 2 — promote (SKILL.md is the weights).** A finding seen across >=3 runs
  (e.g. "land-book yields 0 usable pegs for editorial lane, 3x") or ANY veto
  gets patched into Fleet-learned rules above via skill_manage. The JSONL stays
  as evidence; the skill carries only distilled rules. This mirrors the
  frontend-design fleet-lessons appendix — this loop adds the structured buffer
  and the trigger.

Event schema (one JSON object per line):

- `run`: `{kind, ts, project, platform, direction, sources:[{name, usable,
  blocked}], pegs, constraints_path?, audit, peg_promises_missed[], verdict}`
- `veto`: `{kind, ts, field: direction|sources, proposed, actual, reason?}`
- `note`: freeform lesson candidate — use sparingly

Caps (anti-slop): >300 unpromoted lines = smell, run a distill/promote pass
(`pegslog.py stats`) before the next pegs job; log paths and counts, never
screenshots or credentials.

## Provenance (vetted 2026-12)

Method inspired by the reference-first thesis of Leonxlnx/taste-skill (MIT, 126k
stars, vetted — see `PROVENANCE.md`). NOT installed: it is a
Claude Code-native build system (Stop-hook gate, Node 22+ + Chrome, 38MB bundled
assets, one opinionated house style) whose single house style collides with
per-project direction commitment (frontend-design doctrine). Borrowed: real-references-before-prompt, progressive
disclosure shape, its gates idea (externalized to an explicit audit pass instead).

## Pitfalls

1. **Treating pegs as mood boards.** If the distill step doesn't end in concrete
   constraints (hex roles, font names, motion timing), the pass didn't finish.
2. **Brief gaps are derived, not asked.** "Make it look good" with no direction:
   infer from product + audience, state the inference in one line, proceed.
   Ask only when the product itself is unknown.
3. **Source wander.** Max 4 sources per pass; if nothing usable in 3, the brief is
   wrong, not the internet — go back to step 1.
4. **Font licensing traps.** Peg sites showcase fonts that need licenses; the
   constraint sheet names free equivalents (or flags the cost) before build.

## Verification checklist

- [ ] Brief pinned (product/platform/direction/exemplars) before any fetch
- [ ] 3-4 sources max, matched to platform × direction
- [ ] 8-15 pegs, each with a steal-note (what/why, one line)
- [ ] Constraint sheet emitted (palette/type/motion/skeleton/anti-patterns)
- [ ] Build brief handed to the build skill (frontend-design or equivalent)
- [ ] Companion skills unavailable? Sheet + anti-pattern list still actionable
- [ ] Slop-audit pass ran on the build and named any unmet peg promises
- [ ] Run event logged (`pegslog.py append`) + any veto events
