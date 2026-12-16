#!/bin/bash
# llint_derivation_ask.sh と同じ答えを返す。前と全く同じ問いは <cache.jsonl> の答えを使い、LLM を呼ばない。
# 中断して再開したときに、同じ判定をやり直さないため。<cache.jsonl> は二次情報で、消せば聞き直す。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 3 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <cache.jsonl> <model> <parallel> < questions.jsonl > answers.jsonl"
    echo "example: $BASENAME _review/cache.jsonl sonnet 4 < questions.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_derivation_ask_cached.py" "$@"
