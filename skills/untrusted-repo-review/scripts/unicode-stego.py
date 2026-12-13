#!/usr/bin/env python3
"""unicode-stego.py—flag suspicious unicode in text files (zero-widths, bidi controls, unusual homoglyphs)."""
import sys, os, unicodedata

ZERO = {'​','‌','‍','‎','‏','⁠','⁡','⁢','⁣','⁤','﻿'}
BIDI = {'‪','‫','‬','‭','‮','⁦','⁧','⁨','⁩'}

def scan(path):
    hits = []
    try:
        text = open(path, encoding='utf-8', errors='strict').read()
    except (UnicodeDecodeError, IsADirectoryError, PermissionError):
        return hits
    for i, ch in enumerate(text):
        if ch in ZERO:
            hits.append((i, 'ZERO-WIDTH', f'U+{ord(ch):04X}'))
        elif ch in BIDI:
            hits.append((i, 'BIDI-CONTROL', f'U+{ord(ch):04X}'))
    # non-ASCII letters outside Latin—list unique, count
    odd = {}
    for ch in text:
        o = ord(ch)
        if o >= 0x80 and unicodedata.category(ch).startswith('L') and not unicodedata.name(ch, '').startswith('LATIN'):
            k = f'U+{o:04X} {ch!r} {unicodedata.name(ch, "?")}'
            odd[k] = odd.get(k, 0) + 1
    if odd:
        print(f"  {path}: unusual non-ASCII: " + "; ".join(f"{k} x{v}" for k, v in sorted(odd.items(), key=lambda x: -x[1])[:8]))
    if hits:
        shown = {}
        for _, kind, cp in hits:
            shown[(kind, cp)] = shown.get((kind, cp), 0) + 1
        print(f"  {path}: " + "; ".join(f"{k} {cp} x{v}" for (k, cp), v in shown.items()))
    return hits

def main():
    root = sys.argv[1]
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ('.git', 'node_modules')]
        for fn in filenames:
            if fn.endswith(('.md', '.json', '.html', '.txt', '.yml', '.yaml')):
                total += bool(scan(os.path.join(dirpath, fn)))
    print(f"  files with zero-width/bidi hits: {total}")

main()
