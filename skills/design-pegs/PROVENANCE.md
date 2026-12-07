# Taste Skill vet record (2026-12-06)

Target: Leonxlnx/taste-skill — vetted through a six-step pass (license and
provenance, runtime dependencies, content quality, functional overlap,
monetization funnel).
Verdict: **borrow, don't install.**

## Facts (verified live)

- MIT license (repo-level, LICENSE present); 126,408 stars; created 2026-02-19;
  pushed 2026-12-04 (active); 18 open issues; default branch main.
- Ships ONE skill: `skills/taste-skill/` (SKILL.md name: `design-taste-frontend`,
  self-versioned "tasteskill 2.5.1", 31KB SKILL.md) + install.sh + Claude/Codex
  plugin manifests + tests + CHANGELOG (50KB — rapid release cadence).
- 40MB total: assets/ 38MB (bundled photos), scripts/ 1.6MB (gate.mjs checker),
  references/ 440KB (~20 files: layout/motion/copy/effects/photos/diagrams…),
  library/ 72KB.
- Runtime contract: Node 22+ + Chrome/Edge/Chromium (ffmpeg optional); a Stop
  hook runs gate.mjs against every build (`.taste-skill/build.json` marker);
  gate enforces the skill's nine house rules in a real browser.
- Funnel hunt (step 7): CLEAN. All vendor-domain grep hits inside the skill are
  photo-license "credits" guidance, not marketing or meters. The commercial
  sibling (TasteCode desktop app, tastecode.dev) and sponsors (SerpApi,
  interfaces.dev, React Bits, IMG.LY) live at REPO level (README), not in the
  skill payload. Sibling repos in the org are separate products (earshot, cook,
  cinetic, tastecode).
- Content quality: high — concrete, opinionated, example-rich (figma.com/x.ai as
  the stated bar; per-section rules; copy-voice files; perf budget file).

## Why not install

1. Runtime model mismatch: Stop-hook + bundled browser gate assumes Claude Code;
   agent-native equivalent = an explicit audit pass run per build, not a lifecycle
   hook. A compatible Node (22+) was available in the evaluating runtime, so it
   would run — but the gate
   adds no capability an explicit audit pass lacks.
2. 38MB bundled photography into the skills tree (sync/backup cost) for one
   house aesthetic.
3. Philosophy collision: it prescribes ONE house style; per-project direction
   commitment (frontend-design doctrine) deliberately forbids convergence on a
   signature look across generations. Installing both = contradictory masters.
4. Overlap: its slop-removal/checker role duplicates audit-ai-design-slop +
   no-ai-design-slop (proven in production use), its motion layer duplicates
   motion-craft.

## What we borrowed

- Real-references-before-prompt as the core lane (→ design-pegs SKILL.md).
- Progressive disclosure shape (small SKILL.md + deep reference files).
- The gates idea → externalized: an explicit slop-audit pass IS the gate.

## Source access notes (probed 2026-12)

All ladder sources were live at probe time. Four serve bot-floor 403/429
pages to datacenter IPs — awwwards.com, land-book.com, pageflows.com,
siteinspire.com — and minimal.gallery blocks them entirely: access via a
browser harness with a real UA or fall back to search-cache discovery;
403 ≠ dead, never hammer the floor.

## Also evaluated (same source post)

- ThinkUI (thinkui.xyz) / Uizze (uizze.com) — MCP servers serving UI
  references/screens/fonts to agents. Parked: closed external services; raw
  site browsing covers the need (see the ladder's agent-APIs row).
- Outclass (outclass.design) — mobile-app generation to Figma. Different job;
  out of scope for a reference-acquisition skill.
- Impeccable (impeccable.style) — in-agent slop-removal/QA bar. Covered here
  by the explicit slop-audit pass that closes every build.

## Refresh / re-vet

Re-run this pass if: installing ever becomes desired (re-check runtime model +
house-style collision), or upstream ships a tool-agnostic gate mode. Pin if
partial vendoring ever happens (pin date + commit hash).
