# Provenance

Authored natively for this repo.

## Verification ledger

- 2026-12-09: added "Verifying Public Reachability" and a `/proc/net/tcp`
  listener recipe to `reference/NETWORK.md`, and a Phase 2 pointer to the
  reachability section. The recipe was run on a Linux host with Docker and its
  listener list matched `ss -tln`, IPv4 and IPv6. The traps in the reachability
  section come from audits of hosts that sit behind Docker and a cloud provider
  firewall. The forwarding note in `reference/TAILSCALE.md` was corrected on a
  node that forwards IPv4 and not IPv6.
