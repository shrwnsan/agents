#!/usr/bin/env python3
"""design-pegs run telemetry: append / consult / aggregate (stdlib-only).

Events land in $XDG_DATA_HOME|~/.local/share/agent-skills/design-pegs/events.jsonl —
outside the skills tree (data, not procedure). Three event kinds:
  run   — one per pegs pass: project, platform, direction, sources, outcome
  veto  — operator corrected a derivation (highest-signal taste data)
  note  — freeform lesson candidate (use sparingly)
Loop: consult at run start (recent), append after every run, promote
replicated findings into SKILL.md (see the skill's Self-learning section).
"""
import argparse, collections, json, os, sys, time


def data_path():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(
        os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "agent-skills", "design-pegs", "events.jsonl")


def read_events(path):
    events = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    print(f"warn: skipping malformed line: {line[:60]}",
                          file=sys.stderr)
    return events


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", help="override events file path (testing)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    ap_a = sub.add_parser("append", help="append one event (JSON argv or stdin)")
    ap_a.add_argument("json", nargs="?")

    ap_r = sub.add_parser("recent", help="latest events, optionally filtered")
    ap_r.add_argument("--lane")
    ap_r.add_argument("--project")
    ap_r.add_argument("-n", type=int, default=10)

    sub.add_parser("stats", help="aggregate source x lane yields + veto count")

    a = ap.parse_args()
    path = a.data or data_path()

    if a.cmd == "append":
        raw = a.json if a.json is not None else sys.stdin.read()
        try:
            ev = json.loads(raw)
        except json.JSONDecodeError as e:
            sys.exit(f"invalid event JSON: {e}")
        if not isinstance(ev, dict) or "kind" not in ev:
            sys.exit('event needs "kind" (run|veto|note)')
        ev.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        print(f"logged {ev['kind']} -> {path}")

    elif a.cmd == "recent":
        events = read_events(path)
        if a.lane:
            events = [e for e in events if a.lane in
                      json.dumps([e.get("direction"), e.get("platform"),
                                  e.get("lane")])]
        if a.project:
            events = [e for e in events if e.get("project") == a.project]
        for e in events[-a.n:]:
            print(json.dumps(e, ensure_ascii=False))
        print(f"-- {min(len(events), a.n)} of {len(events)} events", file=sys.stderr)

    elif a.cmd == "stats":
        events = read_events(path)
        agg = collections.defaultdict(lambda: {"runs": 0, "usable": 0, "blocked": 0})
        vetoes = 0
        for e in events:
            if e.get("kind") == "veto":
                vetoes += 1
            if e.get("kind") != "run":
                continue
            lane = f"{e.get('platform', '?')}/{e.get('direction', '?')}"
            for s in e.get("sources", []):
                cell = agg[(lane, s.get("name", "?"))]
                cell["runs"] += 1
                cell["usable"] += int(s.get("usable", 0))
                cell["blocked"] += 1 if s.get("blocked") else 0
        if not agg and not vetoes:
            print("no events yet")
        for (lane, name), c in sorted(agg.items()):
            print(f"{lane:40s} {name:22s} runs={c['runs']} "
                  f"usable_pegs={c['usable']} blocked={c['blocked']}")
        print(f"vetoes logged: {vetoes}")


if __name__ == "__main__":
    main()
