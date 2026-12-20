#!/bin/bash
# JSON Lines の世界モデル(stdin)を、S 式の .wm にして stdout に出す。LLM は使わない。llint_wm_records.sh の逆向き。
# 文の木は <trees.tsv>("文<TAB>木"。llint_prop_tree.sh の出力)から引く。木を読み戻した文が元の文と違えば止まる。
# 署名者は入力のまま引き継ぐ(署名した文が 1 文字も変わらないため)。meta の note は S 式に場所が無いので落ちる。
# 終了コード: 0 = 変換した、2 = 入力・引数の誤り(木の無い文がある場合を含む)
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
usage() {
  { echo "$BASENAME: $1"
    echo "usage: $BASENAME <trees.tsv> < world_model.wm.jsonl > world_model.wm"
    echo "example: $BASENAME trees.tsv < examples/software_install.wm.jsonl > software_install.wm"
    echo; awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 2
}
[ "$#" -eq 1 ] || usage "Wrong number of arguments"
[ -r "$1" ] || usage "Cannot read: $1"
[ ! -t 0 ] || usage "stdin is required"
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_wm_sexpr.py" "$1"
