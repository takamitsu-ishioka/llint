#!/bin/bash
# llint を使えるようにする(冪等)。一致判定 embed 用のライブラリを <repo>/_pylib に入れ、モデルを <repo>/_models に落とす。
# システムの Python には手を入れない。_pylib・_models は二次情報(git の管理外)で、消しても再実行で戻る。
# C++ の芯を make で _build に作る(二次情報。消しても再実行で戻る)。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$#" -ne 0 ]; then
  { echo "$BASENAME: Too many arguments"; echo "usage: $BASENAME"; echo "example: ./$BASENAME"; echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 1
fi
cd "$SCRIPT_DIR"
if [ -d _pylib/fastembed ]; then
  echo "$BASENAME: _pylib already has fastembed; skipping install" >&2
else
  echo "$BASENAME: installing fastembed into _pylib (about 220MB)..." >&2
  pip3 install -q --target _pylib fastembed
fi
echo "$BASENAME: building the C++ core into _build..." >&2
make -s
echo "$BASENAME: fetching the embedding model into _models (first time takes minutes)..." >&2
PYTHONPATH=bin python3 -c 'from llint_embed import Embedder; Embedder().vec("確認")'
echo "$BASENAME: done. Next: bin/llint_document_check.sh <wm> <threshold> embed tsv < props.jsonl" >&2
