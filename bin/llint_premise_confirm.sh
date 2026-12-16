#!/bin/bash
# 通っていない推論を 1 つずつ端末(/dev/tty)に出し、足りない前提をヒトに選ばせ、判断を <log.jsonl> に追記する。
# 原則: AI が選択肢を示し、ヒトが選ぶ。「どれでもない」を必ず入れる。並び順は混ぜ、どの LLM の案かは選んだ後に見せる。
# 前提を選ぶことは <signer> の署名とみなす。<model_a> <model_b> は、別の候補を出すときと、ヒトが書いた文を確かめるときに使う。
# ヒトが書いた文は、2 つのモデルに <times> 回ずつ聞いて確かめる(1 回だけだと、関係の無い文でも通ることがある)。
# exit code: 0 = すべて答えた(または問うものが無い)、1 = 中断(それまでの判断は残る)、2 = 誤り、3 = 前提を 1 つ認めた(問い直しが要る)。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 8 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <log.jsonl> <signer> <session> <model_a> <model_b> <times> <tallies.jsonl> <cache.jsonl> < screened.jsonl"
    echo "example: $BASENAME _premise_log.jsonl kisaburo_y 2026-12-16T10:00:00 sonnet opus 3 _review/tallies.jsonl _review/cache.jsonl < screened.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_confirm.py" "$@"
