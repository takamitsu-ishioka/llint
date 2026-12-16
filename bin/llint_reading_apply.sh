#!/bin/bash
# ヒトが選んだ読み方(ログ)を命題グラフに当てはめて出す。決定的。手順と読んだ「たら」の矢印は消え、前提を問われなくなる。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 2 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <log.jsonl> <signer> < document_propositions.jsonl > corrected.jsonl"
    echo "example: $BASENAME _reading_log.jsonl kisaburo_y < doc.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_reading_apply.py" "$@"
