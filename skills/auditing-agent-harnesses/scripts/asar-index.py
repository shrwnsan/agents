#!/usr/bin/env python3
"""Map hits in an asar archive to the files they sit in.

An asar archive is a 16-byte length prefix, a JSON header, and the file
contents back to back. This tool reads the header once and then answers
three questions: which files the archive holds, how many lie under a
directory, and which file a byte offset belongs to. A count says how often
a needle appears. The file path says whether the code is the app's own
bundle or a vendored package, and that is what attribution needs.

    asar-index.py index TARGET [--depth N]
    asar-index.py files TARGET PREFIX [LIMIT]
    asar-index.py count TARGET [--plain] [--first-party PREFIX] [--offsets]
                        [--context RADIUS] [--max-contexts N] NEEDLE [NEEDLE ...]
    asar-index.py rx TARGET PREFIX REGEX [LIMIT]
    asar-index.py ctx TARGET [--plain] OFFSET [RADIUS]

TARGET is an asar archive, or with --plain a single file such as a sidecar
bundle. --first-party takes the path prefix of the app's own code and may
be repeated; every other path counts as other. Entries the header marks as
unpacked live outside the archive: they are counted and not read.

The tool opens its input for reading only. It never writes, and it never
runs anything from the file. Paths and byte windows are printed as single
lines of printable text. Regular expressions work on bytes, so a class
such as a digit or a word character matches ASCII only.

Exit status is 0 on success and 2 for a missing file, a malformed header,
an out-of-range offset or a bad regular expression.
"""

import argparse
import bisect
import collections
import json
import mmap
import os
import re
import struct
import sys

PREFIX_LENGTH = 16
MAX_PATHS = 12
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


class ArchiveError(Exception):
    """The target is missing, unreadable or not a well-formed archive."""


def one_line(text):
    """Keep printable text on one line without tabs."""
    return CONTROL.sub(".", text).replace("\t", ".")


def printable(data):
    """Return bytes as one line of printable ASCII."""
    return re.sub(rb"[^\x20-\x7e]", b".", bytes(data)).decode("ascii")


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def non_negative(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return number


def under(prefix, path):
    """True when path is prefix itself or lies below it. An empty prefix matches everything."""
    prefix = prefix.rstrip("/")
    return prefix == "" or path == prefix or path.startswith(prefix + "/")


class Archive:
    """An asar archive, or with plain=True a single file that is its only entry."""

    def __init__(self, path, plain=False):
        self.path = str(path)
        try:
            self._file = open(path, "rb")
        except OSError as exc:
            raise ArchiveError(f"{self.path}: cannot be opened ({exc.strerror or exc})") from None
        size = os.fstat(self._file.fileno()).st_size
        if size == 0:
            self._file.close()
            raise ArchiveError(f"{self.path}: file is empty")
        try:
            self.data = mmap.mmap(self._file.fileno(), 0, access=mmap.ACCESS_READ)
        except (OSError, ValueError) as exc:
            self._file.close()
            raise ArchiveError(f"{self.path}: cannot be mapped ({exc})") from None
        self.unpacked = 0
        try:
            self.entries = [(0, size, os.path.basename(self.path))] if plain else self._read_index()
        except ArchiveError:
            self.close()
            raise
        self.starts = [start for start, _, _ in self.entries]

    def _read_index(self):
        if len(self.data) < PREFIX_LENGTH:
            raise ArchiveError(f"{self.path}: shorter than an asar header")
        magic, header_size, _, json_length = struct.unpack("<4I", self.data[:PREFIX_LENGTH])
        if magic != 4:
            raise ArchiveError(f"{self.path}: not an asar archive (pass --plain for a single file)")
        end = PREFIX_LENGTH + json_length
        if header_size < json_length + 8 or end > len(self.data):
            raise ArchiveError(f"{self.path}: header length does not fit the file")
        try:
            header = json.loads(bytes(self.data[PREFIX_LENGTH:end]).decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ArchiveError(f"{self.path}: header is not valid JSON ({exc})") from None
        if not isinstance(header, dict) or not isinstance(header.get("files"), dict):
            raise ArchiveError(f"{self.path}: header has no files table")

        entries = []
        base = 8 + header_size

        def walk(node, parent):
            for name, child in node.items():
                path = f"{parent}/{name}" if parent else name
                if not isinstance(child, dict):
                    raise ArchiveError(f"{self.path}: header entry {path!r} is malformed")
                if "files" in child:
                    if not isinstance(child["files"], dict):
                        raise ArchiveError(f"{self.path}: header entry {path!r} is malformed")
                    walk(child["files"], path)
                elif "offset" in child:
                    try:
                        start = base + int(child["offset"])
                        size = int(child["size"])
                    except (KeyError, TypeError, ValueError):
                        raise ArchiveError(f"{self.path}: header entry {path!r} is malformed") from None
                    entries.append((start, start + size, path))
                else:
                    self.unpacked += 1

        walk(header["files"], "")
        for start, end, _ in entries:
            if start < base or end > len(self.data):
                raise ArchiveError(
                    f"{self.path}: truncated archive, the header describes data beyond the file"
                )
        return sorted(entries)

    def close(self):
        self.data.close()
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def which(self, offset):
        """Return the path of the entry that holds offset."""
        index = bisect.bisect_right(self.starts, offset) - 1
        if index >= 0 and self.entries[index][0] <= offset < self.entries[index][1]:
            return self.entries[index][2]
        return "<between files>"

    def offsets(self, needle):
        find = self.data.find
        position = find(needle)
        while position != -1:
            yield position
            position = find(needle, position + 1)


def show_window(archive, offset, radius, label=""):
    low = max(0, offset - radius)
    high = min(len(archive.data), offset + radius)
    path = one_line(archive.which(offset))
    if label:
        print(f"--- {label} @ {offset} {path} (window {low}..{high})")
    else:
        print(f"--- {path} @ {offset} (window {low}..{high})")
    print(printable(archive.data[low:high]))


def cmd_index(archive, args):
    totals = collections.defaultdict(lambda: [0, 0])
    for start, end, path in archive.entries:
        key = "/".join(path.split("/")[:args.depth])
        totals[key][0] += 1
        totals[key][1] += end - start
    for key in sorted(totals):
        print(f"{totals[key][0]}\t{totals[key][1]}\t{one_line(key)}")
    if archive.unpacked:
        print(f"{archive.unpacked}\t-\t<unpacked: stored outside the archive, sweep them where they lie>")


def cmd_files(archive, args):
    rows = sorted(
        ((end - start, path) for start, end, path in archive.entries if under(args.prefix, path)),
        key=lambda row: (-row[0], row[1]),
    )
    print(f"{len(rows)} files under {args.prefix}")
    for size, path in rows[:args.limit]:
        print(f"{size}\t{one_line(path)}")


def cmd_count(archive, args):
    for needle in args.needles:
        hits = list(archive.offsets(needle.encode("utf-8")))
        files = collections.Counter(archive.which(hit) for hit in hits)
        fields = [f"n={len(hits)}"]
        if args.first_party:
            own = sum(count for path, count in files.items()
                      if any(under(prefix, path) for prefix in args.first_party))
            fields += [f"first-party={own}", f"other={len(hits) - own}"]
        print("needle\t" + one_line(needle) + "\t" + "\t".join(fields))
        for path, count in files.most_common(MAX_PATHS):
            line = f"  {count}\t{one_line(path)}"
            if args.offsets:
                line += "\t" + " ".join(f"@{hit}" for hit in hits if archive.which(hit) == path)
            print(line)
        if len(files) > MAX_PATHS:
            print(f"  … +{len(files) - MAX_PATHS} more paths")
        if args.context is not None:
            for hit in hits[:args.max_contexts]:
                show_window(archive, hit, args.context, f"needle {one_line(needle)}")


def cmd_rx(archive, args):
    try:
        pattern = re.compile(args.regex.encode("utf-8"))
    except re.error as exc:
        raise ArchiveError(f"bad regular expression: {exc}") from None
    if pattern.search(b"") is not None:
        raise ArchiveError("bad regular expression: it matches the empty string")
    found = collections.OrderedDict()
    for start, end, path in archive.entries:
        if not under(args.prefix, path):
            continue
        for match in pattern.finditer(archive.data, start, end):
            found.setdefault(match.group(0), []).append(path)
    rows = sorted(found.items())
    print(f"{len(rows)} distinct matches under {args.prefix}")
    for text, paths in rows[:args.limit]:
        counts = ", ".join(f"{one_line(path)} x{count}"
                           for path, count in collections.Counter(paths).most_common())
        print(f"{len(paths)}\t{one_line(text.decode('utf-8', 'replace'))}\t{counts}")
    if len(rows) > args.limit:
        print(f"… {len(rows) - args.limit} more")


def cmd_ctx(archive, args):
    last = len(archive.data) - 1
    if not 0 <= args.offset <= last:
        raise ArchiveError(f"{archive.path}: offset {args.offset} is outside the file (0..{last})")
    show_window(archive, args.offset, args.radius)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="asar-index.py",
        description="Map hits in an asar archive to the files they sit in.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    index = commands.add_parser("index", help="file counts and bytes per directory")
    index.add_argument("target")
    index.add_argument("--depth", type=positive, default=1, metavar="N",
                       help="how many path components to group by (default 1)")
    index.set_defaults(func=cmd_index)

    files = commands.add_parser("files", help="files under a path prefix, largest first")
    files.add_argument("target")
    files.add_argument("prefix")
    files.add_argument("limit", type=non_negative, default=40, nargs="?")
    files.set_defaults(func=cmd_files)

    count = commands.add_parser("count", help="fixed-string counts per file")
    count.add_argument("target")
    count.add_argument("--plain", action="store_true",
                       help="the target is a single file, not an archive")
    count.add_argument("--first-party", action="append", default=[], metavar="PREFIX",
                       help="path prefix of the app's own code (repeatable)")
    count.add_argument("--offsets", action="store_true", help="list the byte offset of every hit")
    count.add_argument("--context", type=non_negative, metavar="RADIUS",
                       help="print a byte window of this many bytes each side of a hit")
    count.add_argument("--max-contexts", type=non_negative, default=8, metavar="N",
                       help="windows to print per needle (default 8)")
    count.add_argument("needles", nargs="+", metavar="NEEDLE")
    count.set_defaults(func=cmd_count)

    rx = commands.add_parser("rx", help="regular-expression matches under a path prefix")
    rx.add_argument("target")
    rx.add_argument("prefix")
    rx.add_argument("regex")
    rx.add_argument("limit", type=non_negative, default=200, nargs="?")
    rx.set_defaults(func=cmd_rx)

    ctx = commands.add_parser("ctx", help="one byte window around an offset")
    ctx.add_argument("target")
    ctx.add_argument("--plain", action="store_true",
                     help="the target is a single file, not an archive")
    ctx.add_argument("offset", type=int)
    ctx.add_argument("radius", type=non_negative, default=300, nargs="?")
    ctx.set_defaults(func=cmd_ctx)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        with Archive(args.target, plain=getattr(args, "plain", False)) as archive:
            args.func(archive, args)
    except ArchiveError as exc:
        print(f"asar-index: {exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
