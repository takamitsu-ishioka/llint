#!/bin/bash
# 判断のログから、<signer> が認めた前提だけの .wm(S 式、署名あり)を作る。ログがあれば作り直せる(二次情報)。決定的。
# exit code: 0 = 作った、1 = 認めた前提が無い、2 = 入力・引数の誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 2 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <name> <signer> < log.jsonl > accepted.wm"
    echo "example: $BASENAME consultation_wait_accepted kisaburo_y < _premise_log.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_wm.py" "$@"
