#!/bin/bash
# ヒトが質問への答えとして書いた言葉(理由・文の切れ端・書き言葉でないもの)を、それだけで読める事実の文に整える。文は LLM に送られる。
# 入力(JSON Lines): question・written(書いた言葉)。出力: fact(整えた文。整える必要が無ければ written と同じ。事実を述べていなければ null)を足したもの。
# 整えるだけで、記録してよいかは決めない。それはヒトが決める。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <model> < answers.jsonl > facts.jsonl"
    echo "example: $BASENAME opus < examples/fact_controls.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_fact_shape.py" "$@"
