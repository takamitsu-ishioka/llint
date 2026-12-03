#!/bin/bash
# 文書の命題グラフ(JSON Lines, stdin)を世界モデル(.wm)と照合し、飛躍・矛盾・未充足の前提を stdout に報告する。
# LLM は使わない。一致判定はしきい値以上で最も近い命題(アバウト)、照合規則は決定的。
# matcher: text = 文どうしを比べる。w5h1 = 5W1H の欄ごとに比べる。tree = 句構造の木(述語と項)で比べる。
# embed = 文の埋め込みベクトルで比べ、否定・肯定が食い違えば一致させない(要 ./initialize.sh)。
# w5h1・tree の情報が無い命題は text で比べる。
# .wm はカンマ区切りで複数与えられる(例: ヒトが署名した前提と、AI が提案した署名なしの常識)。
# exit code: 0 = 指摘なし、1 = 指摘あり、2 = 入力・引数の誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME <world_model.wm.jsonl[,more.wm.jsonl...]> <threshold 0..1> <text|w5h1|tree|embed> <tsv|json> < document_propositions.jsonl"
    echo "example: $BASENAME examples/software_install.wm.jsonl 0.35 w5h1 tsv < examples/ffmpeg_doc.props.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
}

if [ "$#" -ne 4 ]; then
  usage "Wrong number of arguments"
  exit 2
fi
IFS=',' read -r -a wm_files <<< "$1"
for f in "${wm_files[@]}"; do
  if [ ! -f "$f" ]; then
    usage "World model not found: $f"
    exit 2
  fi
done
if ! [[ "$2" =~ ^(0(\.[0-9]+)?|1(\.0+)?)$ ]]; then
  usage "Threshold must be a number in [0, 1]: $2"
  exit 2
fi
case "$3" in
  text|w5h1|tree|embed) ;;
  *) usage "Unknown matcher: $3"; exit 2 ;;
esac
case "$4" in
  tsv|json) ;;
  *) usage "Unknown format: $4"; exit 2 ;;
esac
if [ -t 0 ]; then
  usage "stdin is required"
  exit 2
fi

PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_document_check.py" "$1" "$2" "$3" "$4"
