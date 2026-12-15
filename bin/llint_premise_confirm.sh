#!/bin/bash
# 足りない前提の候補を端末(/dev/tty)で 1 件ずつヒトに問い、判断(認める・認めない・保留)を <log.jsonl> に追記する。
# 「認める」は <signer> の署名とみなす。<model> は、ヒトが直した文で導けるかを確かめるのに使う。
# exit code: 0 = すべて答えた(または問うものが無い)、1 = 中断(それまでの判断は残る)、2 = 誤り、3 = 1 件認めた(問い直しが要る)。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 4 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <log.jsonl> <signer> <session> <model> < screened.jsonl"
    echo "example: $BASENAME _premise_log.jsonl kisaburo_y 2026-12-16T10:00:00 sonnet < screened.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_confirm.py" "$@"
