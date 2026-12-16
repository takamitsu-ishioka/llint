#!/bin/bash
# 前に認めた前提を、端末(/dev/tty)で選んで取り消す。認めた記録は消さず、取り消しと理由を <log.jsonl> に追記する。
# 取り消した前提は .wm から外れ、次からどの推論の候補にも出ない。理由は、別の候補を出させるときに LLM に渡す。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 2 ] || [ ! -f "$1" ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or log not found"
    echo "usage: $BASENAME <log.jsonl> <signer>"
    echo "example: $BASENAME _premise_log.jsonl kisaburo_y"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_retract.py" "$@"
