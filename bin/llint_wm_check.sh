#!/bin/bash
# 文書の命題グラフ(JSON Lines, stdin)を、S 式の世界モデル(.wm)と照合する。
# llint_wm_serve.sh → llint_wm_records.sh → llint_document_check.sh をつなぐだけの手順。途中の表は一時ファイルに置き、終わったら消す。
# .wm はカンマ区切りで複数与えられる(名前が違うこと)。matcher の w5h1 は、S 式の .wm が 5W1H を持たないので使えない。
# exit code: 0 = 指摘なし、1 = 指摘あり、2 = 入力・引数の誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME <world_model.wm[,more.wm...]> <threshold 0..1> <text|tree|embed> <tsv|json> < document_propositions.jsonl"
    echo "example: $BASENAME examples/software_install.wm 0.6 embed tsv < examples/ffmpeg_doc.props.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
}

[ "$#" -eq 4 ] || usage "Wrong number of arguments"
case "$3" in text|tree|embed) ;; *) usage "Unknown matcher: $3" ;; esac
[ ! -t 0 ] || usage "stdin is required"
IFS=',' read -r -a wm_files <<< "$1"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
list=""
for i in "${!wm_files[@]}"; do
  f="${wm_files[$i]}"
  [ -f "$f" ] || usage "World model not found: $f"
  path="${f//\\/\\\\}"; path="${path//\"/\\\"}"
  printf '(LOAD ("%s"))\n(SHOW)\n' "$path" | "$SCRIPT_DIR/llint_wm_serve.sh" | tail -n 1 \
    | "$SCRIPT_DIR/llint_wm_records.sh" > "$tmp/$i.wm.jsonl" || exit 2
  list="${list:+$list,}$tmp/$i.wm.jsonl"
done

"$SCRIPT_DIR/llint_document_check.sh" "$list" "$2" "$3" "$4"
