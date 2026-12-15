#!/bin/bash
# 問いを 1 つずつ別々に LLM(claude -p)に渡し、導ける・足りない・導けない を答えさせる。前提と文は Anthropic に送られる。
# 答えの形(許した値・使った前提の番号)を検査し、通らなければ 3 回まで聞き直す。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 2 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <model> <parallel> < questions.jsonl > answers.jsonl"
    echo "example: $BASENAME sonnet 4 < questions.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_derivation_ask.py" "$@"
