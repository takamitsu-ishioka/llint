#!/bin/bash
# 命題グラフ(JSON Lines, stdin)を、人が構造を読むための S 式にして stdout に出す(pretty print)。決定的。
# SSoT は表(JSON Lines)で、S 式はその見え方にすぎない。関係は (SUPPORTS 前提 結論) のように型の名前のノードになり、
# 関係を支える関係(命題グラフの再帰構造)は入れ子になる。2 回目以降に現れる命題は (PROP ("d4")) と id だけで書く。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME < propositions.jsonl > graph.sexpr"
    echo "example: $BASENAME < examples/ffmpeg_doc.props.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
}

if [ "$#" -ne 0 ]; then
  usage "Too many arguments"
  exit 1
fi
if [ -t 0 ]; then
  usage "stdin is required"
  exit 1
fi

PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_graph_render.py"
