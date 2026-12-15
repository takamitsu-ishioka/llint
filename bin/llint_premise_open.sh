#!/bin/bash
# 通った推論(LLM 2 つがともに「導ける」と答えたもの)を見分ける。pass = その id を出す、split = 片方だけが「導ける」のものを出す、mark = 割れた推論の候補に印を付ける、drop = 通った推論を除く。決定的。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 2 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <answers_b.jsonl|passed.txt> <pass|split|mark|drop> < answers_or_questions.jsonl"
    echo "example: $BASENAME passed.txt drop < questions.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_open.py" "$@"
