#!/bin/bash
# 命題の一覧（JSON、stdin）と答えの記録から、命題ごとの状態を TSV（id、状態、認めた人）で stdout に出す。何も変えない。
# 状態は ok（今の文を認めた）・changed（前に別の文を認めた）・new（一度も認めていない）。
# 全部が ok なら exit 0、まだのものがあれば exit 1、誤りは exit 2。
set -euo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <answers.jsonl> < document.json"
    echo "example: $BASENAME constitution.accept.jsonl < constitution.review.json"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_review_status.py" "$1"
