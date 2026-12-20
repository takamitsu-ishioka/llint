#!/bin/bash
# 2 つの世界モデル(JSON Lines か、S 式の .wm)が同じ中身かを比べ、違いだけを stdout に出す。LLM は使わない。
# 比べるもの: 名前・提案者・署名者・命題の文と度合い・関係の型と向き。id と順番は比べない(S 式の .wm に id は無いため)。
# 拡張子が .wm なら S 式とみなす。終了コード: 0 = 同じ、1 = 違う、2 = 入力・引数の誤り
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
usage() {
  { echo "$BASENAME: $1"
    echo "usage: $BASENAME <a.wm|a.wm.jsonl> <b.wm|b.wm.jsonl>"
    echo "example: $BASENAME examples/software_install.wm.jsonl examples/software_install.wm"
    echo; awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 2
}
[ "$#" -eq 2 ] || usage "Wrong number of arguments"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
n=0
for f in "$1" "$2"; do
  [ -r "$f" ] || usage "Cannot read: $f"
  n=$((n + 1))
  case "$f" in
    *.wm)
      path="${f//\\/\\\\}"; path="${path//\"/\\\"}"
      printf '(LOAD ("%s"))\n(SHOW)\n' "$path" | "$SCRIPT_DIR/llint_wm_serve.sh" 2> "$tmp/err" | tail -n 1 \
        | "$SCRIPT_DIR/llint_wm_records.sh" > "$tmp/$n" 2>> "$tmp/err" || { cat "$tmp/err" >&2; exit 2; }
      ! grep WARNING "$tmp/err" >&2 ;;
    *) cat "$f" > "$tmp/$n" ;;
  esac
done
python3 "$SCRIPT_DIR/llint_wm_same.py" "$tmp/1" "$tmp/2"
