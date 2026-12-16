#!/bin/bash
# 文書の命題どうし、文書の命題と世界モデルの前提とで、同時には成り立たない組を探す。文は LLM に送られる。
# 2 つのモデルに <times> 回ずつ聞き、1 回でも挙がった組を、挙がった回数つきで出す(見落としの方が多いため)。判断はヒトがする。
# 仮定として置かれた命題(主張の度合い 0.5 未満)と、仮定から導いた結論は、事実と食い違ってよいので調べない。
# 出力(JSON Lines): {"a": 文書の命題の id, "b": もう片方の id(文書の命題か世界モデル), "a_text", "b_text", "hits", "total"}
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 5 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <wm.jsonl[,more.wm.jsonl...]> <model_a> <model_b> <parallel> <times> < document.jsonl"
    echo "example: $BASENAME examples/software_install.wm.jsonl sonnet opus 8 2 < examples/contradiction_doc.props.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_contradiction_find.py" "$@"
