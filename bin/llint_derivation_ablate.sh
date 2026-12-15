#!/bin/bash
# 「導ける」と答えた問いから、使ったと答えた前提を 1 つずつ抜いた問いを作る(答えの裏を取るため)。決定的。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 0 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME < answers.jsonl > ablated_questions.jsonl"
    echo "example: $BASENAME < answers_sonnet.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_derivation_ablate.py" "$@"
