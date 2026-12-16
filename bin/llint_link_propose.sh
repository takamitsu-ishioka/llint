#!/bin/bash
# 接続の言葉(ので・から など)が無いのに、本文が理由と結論として並べている 2 つの命題を出す。
# すべての命題について、前のどの命題とどういう関係かを LLM 2 つに <times> 回ずつ答えさせ、答えがそろった組だけを選ぶ。文書の文は LLM に送られる。
# 入力: 命題グラフ(JSON Lines)。出力: 読み方の問い(kind = link)。当てはめるかどうかは llint_reading_confirm.sh でヒトが答える。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 3 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <model_a> <model_b> <times> < document_propositions.jsonl > links.jsonl"
    echo "example: $BASENAME sonnet opus 2 < _review/read.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_link_propose.py" "$@"
