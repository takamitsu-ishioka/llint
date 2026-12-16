#!/bin/bash
# 足りない前提の候補を、経験だけで はい・いいえ と答えられる質問に直す。前提と推論は LLM に送られる。
# 入力(JSON Lines): premise・x・y・source(本文の段落)・known(もう答えの分かっている事実の一覧)・asked(もう聞いた質問と答えの一覧)。
# 出力: question・statement(いいえ のときに認めたことになる文)・facts(はい の具体例)。known から答えが分かるもの、asked と同じことを聞くものは question が null(後者は same_as に前の質問)。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <model> < premises.jsonl > questions.jsonl"
    echo "example: $BASENAME opus < premises.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_question.py" "$@"
