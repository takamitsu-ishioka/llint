#!/bin/bash
# くり返した答え(LLM 2 つ分をつなげたもの)を推論ごとに数える。<total> 回の全部が「導ける」なら passed。答えが欠けた回は通った数に入れない。決定的。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <total> < answers.jsonl > tally.jsonl"
    echo "example: $BASENAME 6 < answers_of_both_models.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_derivation_tally.py" "$@"
