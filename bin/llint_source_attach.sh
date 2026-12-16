#!/bin/bash
# 命題グラフの命題に、その命題がある本文の段落を付ける。ヒトに問うとき、本文が無いと判断できないため。決定的。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ ! -f "$1" ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, document not found, or no stdin"
    echo "usage: $BASENAME <document.md> < document_propositions.jsonl > with_source.jsonl"
    echo "example: $BASENAME examples/consultation_wait.md < doc.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" split < "$1" > "$tmp"
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_source_attach.py" "$tmp"
