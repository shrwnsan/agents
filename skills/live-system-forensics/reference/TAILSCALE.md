# Tailscale / Tailnet Hygiene Reference

For hosts with a `tailscale0` interface. Run alongside Phase 2 — a tailnet membership is itself an exposure surface (inbound from peers, outbound lateral reach, and a coordination-plane dependency).

Scope: node-side state and *empirical* reachability. The policy file itself (grants, tagOwners) is not readable from a node — probe it (below) rather than trusting documentation.

## Node state (on-box, read-only)

```bash
tailscale status                              # peers, last-seen, health warnings
tailscale status --json | jq '{Self: {Tags: .Self.Tags, KeyExpiry: .Self.KeyExpiry}}'
tailscale status --json | jq -r '.Peer[] | [.HostName, .Online, (.LastSeen // "-"), (.KeyExpiry // "no-expiry"), (.Tags // [] | join(","))] | @tsv'
tailscale debug prefs | grep -E '"(RunSSH|RouteAll)"'
tailscale debug prefs | grep -A3 AdvertiseRoutes
tailscale lock status
tailscale serve status   # and: tailscale funnel status
```

Enumerate peers from the JSON, not the human table — the table elides and truncates, and reading it by eye misses stale duplicates.

Interpretation:

- **Key expiry**: `KeyExpiry: null` = disabled. For servers, disabled is correct — a lapsed key is a *lockout* requiring console access, not a security control. Tagged devices have expiry disabled by default; untagged devices re-authenticate about every 180 days unless disabled.
- **RunSSH** (Tailscale SSH interception): either state can be deliberate — check against the host's documented intent. It changes what "SSH reachable" means (identity-based vs key-based).
- **AdvertiseRoutes containing `0.0.0.0/0` or `::/0`** on a node that does not forward that address family is a broken exit-node advert: any peer selecting it as exit node loses connectivity. Source of the health warning "Subnet routing is enabled, but IP forwarding is disabled". Check both `net.ipv4.ip_forward` and `net.ipv6.conf.all.forwarding`. A host can forward IPv4, because Docker turns it on, and still not forward IPv6, and the warning appears. Either enable forwarding deliberately, or clear the advert (`sudo tailscale set --advertise-exit-node=false`).
- **Tailnet Lock**: "NOT enabled" means the coordination plane can add nodes without a device signature. Enabling it puts a trusted device in the signing path of every new node (control-plane-compromise insurance; one signing step per new device).
- **serve / funnel**: `tailscale serve` entries are tailnet-only by default; `funnel` entries are publicly reachable from the internet — enumerate them and confirm each is intended.

## Hygiene sweep (admin console — not doable from the node)

- **Stale peers**: offline >90 days, expired keys, duplicate re-registrations (same hostname, two node entries). Remove — they are admin-surface noise and expiry-alarm fodder.
- **ACL reality check**: policy drifts and old documentation lies (catch-all grants get tightened, new serve ports get added without grants). Never report ACL posture from memory — probe it (below).
- **Tagging**: `tag:`-ged nodes are identity-independent (ACL targeting, expiry-off); untagged devices inherit the owner's identity grants.

## Empirical cross-node ACL matrix

ACLs must be probed, not assumed. Run from any *second* tailnet node against the target's tailscale IP.

**Classify by latency, not pass/fail.** A refused connection and a dropped one both "fail" — and mean opposite things:

| Result | Meaning |
|---|---|
| connects | permitted, listener up |
| refused, fast | **ACL permits** — packets flow end-to-end, the target just has no listener on that port |
| times out | **ACL drops** — policy denies this path |

A pass/fail probe reports a permitted-but-closed port as BLOCKED and understates exposure.

Grants are per-port, not per-host: a node that answers on 22 may still drop every other port. Never infer a host's exposure from one port's result — probe each port you care about.

```bash
# Probe one port; prints OPEN / REFUSED / DROP.
# bash required (/dev/tcp); timeout bounds the DROP case.
probe() {
  local ip=$1 port=$2 t0
  t0=$(date +%s%N)
  if timeout 3 bash -c "</dev/tcp/$ip/$port" 2>/dev/null; then
    echo "$port OPEN"
  elif (( ($(date +%s%N) - t0) < 1500000000 )); then
    echo "$port REFUSED"      # < 1.5 s = reached the target
  else
    echo "$port DROP"
  fi
}

TARGET=<TARGET_TS_IP>
for p in 22 443 8080 8443; do probe "$TARGET" "$p"; done
probe "$TARGET" 62078           # positive control: a port known open on the target class
```

- **Include a positive control** — a port known open on the target (e.g. an iPhone's `:62078`). If even that times out, the path to that node is ACL-dropped. Expect OPEN or DROP on a grants-scoped tailnet: REFUSED shows up only where a grant covers a port nothing listens on.
- **Test both directions.** Device → server (is the admin path open?) and — more important for blast radius — **server → user devices**: a compromised server must not be able to pivot, so on a locked-down tailnet every port to phones and laptops drops.
- **The silent-drop tell**: a port where the listener *binds* on the target but cross-node probes time out is an ACL drop, not a broken service. It reads exactly like a dead upstream — check ACLs before debugging the service. New `tailscale serve` ports are invisible cross-node until a grants entry names them.

## Limits

- Written for the SaaS control plane. Self-hosted (Headscale) nodes share the CLI and probing method but differ in policy tooling and have no admin console.
- Without `jq`, fall back to `tailscale status` (human table) and read it line by line.
