#!/usr/bin/env bash
# repo-scan.sh—static untrusted-repo scan (fixed checklist, no execution of target code)
# usage: repo-scan.sh <dir>
set -euo pipefail
DIR="${1:?usage: repo-scan.sh <dir>}"
[ -d "$DIR" ] || { echo "not a directory: $DIR" >&2; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"
echo "== repo-scan: $DIR  $(date -u +%FT%TZ) =="

echo ""; echo "[1] unicode stego (zero-widths, bidi, homoglyph confusables) in .md/.json/.html/.txt"
python3 "$HERE/unicode-stego.py" "$DIR" || true

echo ""; echo "[2] network / exec / env surface in code and structured files"
grep -rInE "fetch\(|https?://|XMLHttpRequest|WebSocket|child_process|exec(Sync|File)?\(|spawn(Sync)?\(|eval\(|new Function|process\.env" \
  "$DIR" --include='*.js' --include='*.mjs' --include='*.cjs' --include='*.ts' --include='*.py' --include='*.sh' \
  --include='*.json' --include='*.yml' --include='*.yaml' --include='*.html' \
  | grep -v node_modules | head -80 || echo "(no hits)"

echo ""; echo "[3] package lifecycle scripts (postinstall/preinstall/prepare)"
find "$DIR" -name package.json -not -path '*/node_modules/*' -print0 | xargs -0 python3 -c "
import json,sys
skipped=0
for f in sys.argv[1:]:
    try:
        s=json.load(open(f)).get('scripts',{})
    except Exception:
        skipped+=1
        continue
    hits={k:v for k,v in s.items() if k in ('postinstall','preinstall','prepare','prepare-dev')}
    if hits: print(f, hits)
if skipped: print(f'(unparseable package.json skipped: {skipped})')
" || true

echo ""; echo "[4] committed archives (inspect before trusting)"
find "$DIR" \( -name '*.zip' -o -name '*.tar' -o -name '*.tgz' -o -name '*.whl' \) | grep -v node_modules | head -20 || true

echo ""; echo "[5] vendor provenance markers (licenses, pins, sha256 stamps)"
find "$DIR" \( -iname 'LICENSE*' -o -iname 'NOTICE*' -o -iname '*PROVENANCE*' \) -not -path '*/node_modules/*' | head -30 || true

echo ""; echo "[6] python deep scan (optional: ty + bandit, WARN-tier advisory)"
if find "$DIR" -name '*.py' -not -path '*/node_modules/*' | grep -q .; then
  if command -v ty >/dev/null 2>&1; then
    ty check "$DIR" || true
  else
    echo "(skipped: ty not installed)"
  fi
  if command -v bandit >/dev/null 2>&1; then
    bandit -r "$DIR" -x '*/node_modules/*' -q || true
  else
    echo "(skipped: bandit not installed)"
  fi
else
  echo "(skipped: no python files in target)"
fi

echo ""; echo "== done. Static output only—nothing from the target was executed. =="
