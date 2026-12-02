#!/bin/bash
# 命題グラフの候補(JSON Lines, stdin)を端末で 1 件ずつ確認し、採用・修正したものだけを stdout に出す。
# 対話は端末(/dev/tty)で行い、確定したデータだけをパイプに流す。
# exit code: 0 = 確定して出力した、1 = 中断した(何も出力しない)、2 = 入力・引数の誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME < candidates.jsonl > confirmed.jsonl"
    echo "example: bin/llint_text_parse.sh sonnet < examples/ffmpeg_doc.md | $BASENAME >> _ffmpeg_doc.confirmed.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
}

if [ "$#" -ne 0 ]; then
  usage "Too many arguments"
  exit 2
fi
if [ -t 0 ]; then
  usage "stdin is required"
  exit 2
fi

PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_proposition_edit.py"
