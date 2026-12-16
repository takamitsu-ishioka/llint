#!/bin/bash
# 命題グラフから、読み方が 2 通り以上ある所(手順か推論か・並列か鎖か・指示語の指す先)を拾い、選択肢を付けて出す。
# 指示語だけは <model> にも指す先を答えさせ、今の読みと同じなら問わない。文書の文は Anthropic に送られる。<model> は文書を読ませたのとは別のものにする。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <model> < document_propositions.jsonl > readings.jsonl"
    echo "example: $BASENAME opus < doc.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_reading_questions.py" "$@"
