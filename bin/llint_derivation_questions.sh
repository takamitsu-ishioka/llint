#!/bin/bash
# 文書の推論ごとに「.wm の前提の全部と X から Y が導けるか」という問い(JSON Lines)を作る。決定的。
# doc = 命題グラフ(llint_tree_split.sh の出力)の supports から作る。controls = 答えの分かっている対照(id, x, y, expected)から作る。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 2 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <wm.jsonl[,more.wm.jsonl...]> <doc|controls> < document_propositions.jsonl > questions.jsonl"
    echo "example: $BASENAME examples/consultation_wait.wm.jsonl controls < examples/derivation_controls.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_derivation_questions.py" "$@"
