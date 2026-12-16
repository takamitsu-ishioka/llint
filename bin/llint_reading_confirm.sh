#!/bin/bash
# 読み方の問いを、はい・いいえ で答えられる質問にして端末(/dev/tty)に 1 つずつ出し、答えを<log.jsonl> に追記する。前に答えた所は問わない。
# exit code: 0 = すべて答えた(または問うものが無い)、1 = 中断(それまでの選択は残る)、2 = 誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 2 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <log.jsonl> <signer> < readings.jsonl"
    echo "example: $BASENAME _reading_log.jsonl kisaburo_y < readings.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_reading_confirm.py" "$@"
