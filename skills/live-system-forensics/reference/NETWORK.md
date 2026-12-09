# Network Analysis Reference

## Essential Commands

### List All Connections
Always use `-n` (skip reverse DNS — faster, and avoids generating DNS queries that reveal you're inspecting):
```bash
lsof -i -P -n
lsof -i -P -n | grep -E "(LISTEN|ESTABLISHED)"
```

### Find Process by Port
```bash
lsof -nP -i :<PORT>
lsof -nP -i :443
lsof -nP -i :8080
```

### Find Ports by Process
```bash
lsof -nP -i -a -p <PID>
```

### Established Connections Only
```bash
lsof -i -P -n | grep ESTABLISHED
```

Note: filtering with `grep ESTABLISHED` excludes TIME_WAIT/CLOSE_WAIT by definition (they're separate states). To see those dying sockets explicitly — a pile of CLOSE_WAIT on one process can indicate a stalled or beaconing service:
```bash
lsof -i -P -n | grep -E "(TIME_WAIT|CLOSE_WAIT)" | awk '{print $1}' | sort | uniq -c
```

### Outbound Connections
```bash
lsof -i -P -n | grep -v LISTEN
```

### Without `ss` or `lsof`: `/proc/net/tcp`

Minimal containers often have neither. The kernel table is always there. Each address is little-endian hex, and the IPv6 table stores its four 32-bit words separately, so decode both with Python's standard library:

```bash
python3 - <<'PY'
import socket
for path in ("/proc/net/tcp", "/proc/net/tcp6"):
    for line in open(path).read().splitlines()[1:]:
        f = line.split()
        if f[3] != "0A":                      # 0A = LISTEN
            continue
        addr, port = f[1].split(":")
        raw = bytes.fromhex(addr)
        raw = raw[::-1] if len(raw) == 4 else b"".join(raw[i:i + 4][::-1] for i in range(0, 16, 4))
        ip = socket.inet_ntop(socket.AF_INET if len(raw) == 4 else socket.AF_INET6, raw)
        print(f"{ip}:{int(port, 16)} uid={f[7]}")
PY
```

The uid names the owner when there are no process tools. Loopback rows are included, so apply the same loopback filter you would with `lsof`. This lists listeners only; it cannot map an established connection to a process.

## Verifying Public Reachability

A listener and a firewall rule are local facts. Reachability is a fact about the path. Check both before reporting a port as public or private, because each half alone has traps.

### The Docker trap: `ss` is necessary but not sufficient

Docker publishes a container port by inserting DNAT rules in the nat PREROUTING chain, which runs before the filter INPUT chain. Traffic to a published port is rewritten to the container address and takes the FORWARD path, so the host's INPUT chain never sees it.

- `ss -tulpn` shows only the host-side bind, the docker-proxy listener. That is the scope of the publish, not whether it is reachable.
- An INPUT chain with a DROP or REJECT catch-all and no rule for a port is not evidence that the port is closed when a container publishes it. Read the `DOCKER` and `DOCKER-USER` chains and the port column of `docker ps`.
- `DOCKER-USER` is also the place to restrict published ports. It sits on the FORWARD path and survives container restarts, which rules in INPUT do not.
- The reverse trap also exists. A strict INPUT chain makes an agent over-report exposure for ordinary host daemons and under-report it for containers. Judge each listener by its own path.

### External vantage is the ground truth

Binds, firewall rules and NAT tables form a hypothesis. Confirm it from outside the host when the conclusion matters.

- A second machine you own, connecting to the target's public address, tests the provider firewall and the host stack end to end. It keeps working when probe services are down.
- A free multi-vantage probe service gives confirmation from several places and shows where a packet was dropped. A connect timeout usually means a provider firewall dropped it before the host. A refusal means it reached the host.

Gotchas:

- Probe services differ in how they report success. Read one result by hand before parsing any. A parser that expects a `status` field can read every success as a failure.
- A cloud provider may map a public address one to one onto a private one. A listener bound to the private address is then still on a public path. Binding to a private address proves privacy only when nothing maps to it.
- A TCP-only probe leaves UDP unverified. Report a permitted UDP port as unverified, not as open or closed.
- IPv6 rules that look harmless on a host with no global IPv6 address become live the moment the provider assigns one. Audit both tables and report permissive IPv6 rules as latent exposure.

### Changing exposure

When tightening network exposure, or auditing after someone else did:

1. Confirm a way in that does not depend on what you are about to change, such as the provider's console.
2. Bring up the new access path and verify it end to end.
3. Close the old path.
4. Probe again from outside. The old path must time out, not refuse.

Never close a path and test the replacement in the same step. A lockout you cannot recover from is an incident, not a finding.

## Classifying Connections

- Map every connection/listener to its owning process first; unexplained owners are the finding, not the destination.
- Check destinations against the per-host `ALLOWLIST.md` in this directory (VPN endpoints, messaging DCs, sync hosts, etc.).
- Not allowlisted → `unknown` → investigate the process, not just the IP.

## Suspicious Indicators

- Connections to unknown/unusual domains
- Processes with no associated app making network calls
- Unusual ports (above 49152 are dynamic, but check for well-known ports)
- Connections to known malicious IPs/domains
- Processes listening on all interfaces (0.0.0.0) unexpectedly

## Quick Check Script

```bash
echo "=== Network Connections ==="
lsof -i -P -n | grep -E "(LISTEN|ESTABLISHED)" | head -30

echo "=== Suspicious Ports ==="
lsof -i -P -n | grep -v -E "(localhost|127.0.0.1|::1)"
```
