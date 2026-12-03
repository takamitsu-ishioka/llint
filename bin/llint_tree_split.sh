#!/bin/bash
# 文書の節構造(S 式, stdin)を、命題と命題グラフ(JSON Lines)に分けて stdout に出す。LLM は使わない(決定的)。
# 節 1 つが命題 1 つになり、従属節 → 主節 に接続表現の型(<connectives.tsv>)の命題グラフ [前提, 結論] を作る。
# AND(そろって 1 つの前提になる節)は型 and の命題グラフになる。文書全体は型 doc の命題グラフ g0 になる。
# 入力は llint_text_tree.sh の出力。文法は llint_tree_split.py の先頭を参照。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME <connectives.tsv> < document.sexpr > propositions.jsonl"
    echo "example: $BASENAME connectives.tsv < examples/ffmpeg_doc.sexpr"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
}

if [ "$#" -ne 1 ]; then
  usage "Wrong number of arguments"
  exit 1
fi
if [ ! -f "$1" ]; then
  usage "Connective table not found: $1"
  exit 1
fi
if [ -t 0 ]; then
  usage "stdin is required"
  exit 1
fi

PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_tree_split.py" "$1"
