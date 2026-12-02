#!/bin/bash
# 文書の命題グラフ(JSON Lines, stdin)を世界モデル(.wm)と照合し、飛躍・矛盾・未充足の前提を stdout に報告する。
# LLM は使わない。一致判定は文字バイグラムの Jaccard 係数(しきい値以上で一致)、照合規則は決定的。
# exit code: 0 = 指摘なし、1 = 指摘あり、2 = 入力・引数の誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME <world_model.wm.jsonl> <threshold 0..1> <tsv|json> < document_propositions.jsonl"
    echo "example: $BASENAME examples/software_install.wm.jsonl 0.35 tsv < examples/ffmpeg_doc.props.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
}

if [ "$#" -ne 3 ]; then
  usage "Wrong number of arguments"
  exit 2
fi
if [ ! -f "$1" ]; then
  usage "World model not found: $1"
  exit 2
fi
if ! [[ "$2" =~ ^(0(\.[0-9]+)?|1(\.0+)?)$ ]]; then
  usage "Threshold must be a number in [0, 1]: $2"
  exit 2
fi
case "$3" in
  tsv|json) ;;
  *) usage "Unknown format: $3"; exit 2 ;;
esac
if [ -t 0 ]; then
  usage "stdin is required"
  exit 2
fi

PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_document_check.py" "$1" "$2" "$3"
