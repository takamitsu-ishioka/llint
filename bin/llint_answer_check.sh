#!/bin/bash
# 写し(llint_cache_issue.sh)を読んだ主体の答えを、憲法と照らす。憲法の解釈の決着をつける部品(2026-12-19、山田喜三郎の方針)。
# 入力(stdin): {"question": ..., "answer": ...} の JSON 1 つ。質問・答え・憲法の文は LLM に送られる。
# 印にある 2 つのモデルに 1 回ずつ、答えと食い違う憲法の行を挙げさせ、突き合わせはスクリプトがする。
# 写しに判例(ヒトが決めた読み方)があれば、その行と一緒に渡し、モデル自身の読み方より優先させる。
# 出力(JSON Lines): {"verdict": "conflict"(2 つとも挙げた) | "split"(1 つだけ挙げた。決めるのはヒト), "rule": 憲法の文, "models": [...]}
# 誤りの断定ではなく、問いとして使う。exit code: 0 = 指摘なし、1 = 指摘あり、2 = 入力の誤り、または LLM の答えが足りず照らせなかった。
set -euo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  { echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <cache_dir> < question_and_answer.json"
    echo "example: $BASENAME ~/.ghost_constitution < examples/answer_check.json"
    echo; awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 -B "$SCRIPT_DIR/llint_answer_check.py" "$1"
