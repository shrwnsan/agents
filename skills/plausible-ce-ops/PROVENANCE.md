# Provenance

- Schema findings (events vs events_v2, events_v2 columns, empty-legacy-table
  signature) verified against a live Plausible CE v3-era stack
  (ClickHouse 24.12.6); all example queries executed for real.
- Stats API pairing rules (metric/dimension combinations, pagination object,
  filter wildcards, date-range tokens) cross-checked against the community
  skill alexanderop/claude-plausible-analytics; that repo is unlicensed, so
  no text was copied — the rules were treated as API-behavior claims and
  re-expressed in our own words.
- Platform referrer-behavior notes are operational observations from real
  traffic, not vendor documentation; treat the Instagram and Threads rows as
  empirically stable, not contractual.
- Goal/props/BASE_URL findings verified live on a CE v3.2.1 stack
  (2026-11-26): `bin/plausible rpc` checks against the running release, the
  `custom_props` null crash reproduced and reverted on the goals table,
  ClickHouse mirrors of the prop-key suggestions query, and a websocket
  handshake probe distinguishing origin rejection (403 Cowboy) from
  transport success (101).
- Script fixes verified live on a CE v3 stack (2026-12-09): `verify --minutes`
  finds with a 3-day window an event two days old that the default 5-minute
  window misses, and `raw` with an unqualified table name returns the same row
  as the qualified form, because `--db` is now sent as the
  `X-ClickHouse-Database` header on every query. Also fixed: `--db` used to
  overwrite the module's own default, so a second call in one process
  inherited it. Ten offline tests in `scripts/tests/test_plausible.py` run
  against a stub ClickHouse server.
- Egress disclosure: connects only to the configured ClickHouse HTTP endpoint
  (or, if a human runs the Stats API fallback, the Plausible app host).
  Read-only: the bundled script refuses any non-SELECT statement. Credential
  sources are user-named env vars (PLAUSIBLE_CH_USER / PLAUSIBLE_CH_PASSWORD)
  resolved at runtime; values are never printed, logged, or transmitted
  anywhere except the configured ClickHouse host itself.
