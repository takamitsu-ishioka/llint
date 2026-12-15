#!/bin/bash
# 2 つの LLM の答えを突き合わせ、yes(両方が導けると答え、前提を抜くと崩れる)・no・split(ヒトに返す)に分けて TSV で出す。LLM は使わない。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 4 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <answers_a> <ablated_answers_a> <answers_b> <ablated_answers_b>"
    echo "example: $BASENAME a.jsonl a_ablated.jsonl b.jsonl b_ablated.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_derivation_compare.py" "$@"
