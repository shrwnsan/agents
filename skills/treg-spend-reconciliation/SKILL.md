---
name: treg-spend-reconciliation
description: Read the true billed cost of a task run on treg.to, the tool catalog that meters other providers' APIs against one prepaid balance. Captures per-call charges at call time, resolves the task or window total from the org usage endpoints, appends a task-grained row to a local ledger, and reconciles the metering UI's doubled rows against the balance. Use when the user asks what a treg call, task, or date range cost, asks to log or reconcile treg spend, or asks why the treg activity view shows more billed rows than calls made.
allowed-tools:
  - Bash(curl *)
  - Bash(python3 *)
  - Bash(mkdir *)
  - Bash(tee *)
metadata:
  version: "1.0.0"
---

# Treg spend reconciliation

A routed call on treg.to bills once but reports itself in three places, and two of them disagree
with each other. This skill turns the disagreement into an exact number: what a task cost, in
micro-dollars, from the API alone.

## How treg meters

One catalog call fans out into legs: the `treg.*` wrapper endpoint plus the provider endpoint that
served it. The wrapper sets the price; the provider leg is visibility, not a second bill. Both legs
appear as their own row in the web app's activity view, each with a COST column. Summing those rows
overcharges by 2x.

## Capture at call time (per task)

Every response carries a `_treg` block. Keep it:

```bash
curl -s -X POST "https://treg.to/call/<catalog.id>" \
  -H "content-type: application/json" \
  -d '{"...": "..."}' | tee resp.json | python3 -c \
  "import json,sys; print(json.load(sys.stdin)['_treg']['charged_micro'])"
```

`charged_micro` is the only place the per-call charge lives. It is not recoverable afterwards —
running a paid call again just to read its metering bills you twice. Persist it when the call
happens.

A routed miss returns 200 with an empty output (for people lookups, `output.email == null`) and is
free. A 200 with a result is a hit and bills.

## Resolve the task total (afterwards)

Three endpoints, one gotcha each:

```bash
# org id is the INTEGER from /auth/me, not the org slug — the slug 400s
curl -s "https://treg.to/auth/me"          # -> org_id: 123456
curl -s "https://treg.to/orgs/123456/usage/spend?from=2026-01-01&to=2026-01-31"
# -> {"spent_micro": N, "charges": K}     # the billed totals for the window

curl -s "https://treg.to/orgs/123456/usage"      # per-tool call counts (counts both legs)
curl -s "https://treg.to/billing"                # balance_micro — ground truth
```

- `charges` counts *billed* calls. The activity UI and `/usage` both count routing legs, so a call
  that spent one wrapper charge reads as two.
- `spent_micro` from `/usage/spend` should equal the sum of captured `charged_micro` values for the
  window. When it does not, `balance_micro` wins: it is what actually decremented.
- Free-credit accounts can show `spent_today_micro: 0` on `/usage/me` while calls still carry real
  charges — use `/usage/spend` for the honest number.

## Ledger

Keep one append-only ledger at `~/.local/share/agent-skills/treg-spend-reconciliation/ledger.jsonl`
(create with `mkdir -p`). One JSON object per task, not per call:

```json
{"date":"2026-12-08","task":"find and verify a contact email","calls":4,"providers":["a.b","c.d"],"total_micro":3750,"outcome":"email found, verified valid"}
```

Append at task close from the captured `charged_micro` values. Spend records are account data:
gitignore any copy a repo workflow might pick up, and never commit the ledger.

## Log discipline

Roll the sum up at task close and cross-check once against `/usage/spend` for the window.
Task-grained rows are the convention: per-call rows invite exactly the doubled-counting error this
skill exists to prevent.

## Discovery note

The org endpoints live in `openapi.json` but are absent from treg's `llms.txt` and CLI reference.
When a provider documents a call loop but not its metering, read the OpenAPI spec before concluding
the data is unexposed — the billing truth usually sits one undocumented path away.
