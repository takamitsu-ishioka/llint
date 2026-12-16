#!/bin/bash
# 通った推論(集計のどこかで passed になったもの)を、stdin の問い・候補から除く。認めた前提は増えるだけなので、一度通れば通ったままとみなす。決定的。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <tallies.jsonl> < questions_or_candidates.jsonl"
    echo "example: $BASENAME _review/tallies.jsonl < questions.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_open.py" "$@"
