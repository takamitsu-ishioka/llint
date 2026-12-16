#!/bin/bash
# 言いすぎの文を、ある事実があっても言える強さに書き直した案を LLM に出させる。文と事実は LLM に送られる。
# 入力(JSON Lines): x・y(文章の理由と結論)・fact(事実)・source(段落)。出力: rewrites(案。3 つまで)を足したもの。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <model> < claims.jsonl > rewrites.jsonl"
    echo "example: $BASENAME opus < claims.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_rewrite_propose.py" "$@"
