# Research 003: Sandbox Lane Constraints

Notes on the sandbox constraints that shape how factory lanes behave, with the
incidents that motivated each rule.

## Lanes write only inside their spawn directory

Each lane gets a spawn directory and must treat it as the only writable area.
A builder once attempted to write into a sibling worktree and hit a read-only
filesystem error. The sibling tree belongs to another lane's sandbox namespace,
so the mount is exposed read-only even when the path looks reachable. Lanes
should resolve all outputs under their own spawn directory and never assume a
path visible in the filesystem is writable.

## Sandboxed lanes see private temp dirs

Scratch files staged in /dev/shm were unreachable to a receiving lane: the
staging area does not cross sandbox namespaces, so each lane sees its own
private instance of the temp directory. Handoffs between lanes therefore need
an explicit channel — a file inside the shared repository area or a message on
the coordination channel — not a temp-dir drop. Treat /dev/shm and /tmp as
lane-private scratch space with no cross-lane visibility.

## program_status is the lane state channel

Lane progress, readiness, and failure signals should be published through the
program_status channel. Because sandbox namespaces isolate filesystem side
channels, status cannot be reliably conveyed through temp files or shared
paths. Writing state to program_status keeps it visible to the coordinator
regardless of lane isolation, and gives consumers a single, consistent place
to read lane state.

## Per-team log files beat shared ones

Concurrent lanes appending to one shared log under /tmp created a collision
risk: interleaved or clobbered writes when teams ran at the same time. Give
each team its own log file instead. Per-team logs keep writes isolated, make
ownership of every line unambiguous, and simplify cleanup when a team's run
ends.
