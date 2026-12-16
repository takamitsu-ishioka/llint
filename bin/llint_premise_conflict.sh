#!/bin/bash
# 新しい答え(new)と両立しない、前の答え(known)を LLM に挙げさせる。文は LLM に送られる。
# 入力(JSON Lines): new・known(文の一覧)。出力: conflicts(known のうち、new と同時には成り立たない文)を足したもの。
# 見つけるだけで、どちらが正しいかは決めない。それはヒトが決める。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <model> < answers.jsonl > conflicts.jsonl"
    echo "example: $BASENAME opus < examples/conflict_controls.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_conflict.py" "$@"
