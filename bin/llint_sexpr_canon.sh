#!/bin/bash
# S 式を読み、ハッシュコンシングしたセル（C++ の芯）から同じ整形で書き戻す。
# 入力は stdin、出力は stdout。stderr に木の数・作ったセルの数・共有で節約したセルの数を出す。
# 終了コード: 0 = 成功、2 = 入力・引数の誤り
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$SCRIPT_DIR/../_build/llint_sexpr_canon"

if [ "$#" -ne 0 ]; then
  { echo "$BASENAME: Too many arguments"; echo "usage: $BASENAME < input.sexpr"; echo "example: $BASENAME < examples/ffmpeg_doc.sexpr"; echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 2
fi
if [ ! -x "$BIN" ]; then
  echo "$BASENAME: $BIN not found" >&2
  echo "Next: run ./initialize.sh (or make) in the repository root" >&2
  exit 2
fi
"$BIN"
