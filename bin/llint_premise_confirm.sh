#!/bin/bash
# 通っていない推論の足りない前提を、はい・いいえ で答えられる質問にして端末(/dev/tty)で聞き、答えを <log.jsonl> に追記する。
# 原則: 規則を見せて判断させない。経験で答えられる質問をする。答えは <signer> の署名とみなす。
# 質問は反例を尋ねる(はい = 前提が崩れる)。いいえ なら答えたとおりの文を、はい なら選んだ具体例を、前提として記録する。
# 質問は <model_b> が作る。ほかの質問を考えるときは <model_a> <model_b> の両方を使う。
# 待ち時間を減らすため、質問を見せている間に次の質問を作り、答えた後の問い直し(<judge command>)は裏で進める。
# exit code: 0 = すべて答えた(または問うものが無い)、1 = 中断(それまでの答えは残る)、2 = 誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -lt 7 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <log.jsonl> <signer> <session> <model_a> <model_b> <work_dir> <judge command...> < screened.jsonl"
    echo "example: $BASENAME _premise_log.jsonl kisaburo_y 2026-12-16T10:00:00 sonnet opus _review/x llint_premise_judge.sh ... < screened.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_premise_confirm.py" "$@"
