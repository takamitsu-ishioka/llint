#!/bin/bash
# 芯の (GRAPH ...)(stdin。llint_wm_serve.sh の SHOW の答え)を、検査器が読む JSON Lines の .wm に直して stdout に出す。
# 検査器に無い形(OR・XOR など)は落とし、stderr に警告する。署名は S 式の書き方が未決なので、署名なしで出す。
# .wm ファイルから検査まで通すときは llint_wm_check.sh を使う。
# exit code: 0 = 変換した、2 = 入力・引数の誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$#" -ne 0 ] || [ -t 0 ]; then
  {
    if [ "$#" -ne 0 ]; then echo "$BASENAME: Too many arguments"; else echo "$BASENAME: stdin is required"; fi
    echo "usage: $BASENAME < graph.sexpr > world_model.wm.jsonl"
    echo "example: printf '(LOAD (\"examples/software_install.wm\"))\\n(SHOW)\\n' | llint_wm_serve.sh | tail -n 1 | $BASENAME"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi

PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_wm_records.py"
