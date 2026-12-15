#!/bin/bash
# 「足りない」と答えられた前提を、ヒトに見せる前にふるいにかける問い(JSON Lines)を作る。決定的。
# 答えさせるのは、その前提を提案したのとは別のモデルにする。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 0 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME < answers.jsonl > screening_questions.jsonl"
    echo "example: $BASENAME < answers_opus.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_candidates.py" "$@"
