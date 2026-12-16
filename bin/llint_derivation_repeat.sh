#!/bin/bash
# 同じ問いを <times> 回ずつに増やす。LLM の答えは揺れるので、1 回の答えでは決めない。元の id は of に残す。決定的。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <times> < questions.jsonl > repeated.jsonl"
    echo "example: $BASENAME 3 < questions.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_derivation_repeat.py" "$@"
