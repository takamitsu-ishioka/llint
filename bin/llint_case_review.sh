#!/bin/bash
# 答えと憲法の食い違いの記録（llint_answer_check.sh の指摘。Ghost なら ~/.ghost_ask/cases.jsonl）を、1 件ずつ画面でヒトに見せ、決めてもらう。
# 聞くのは「この答えは、この行に背いていますか？」。答えは「背いている・背いていない・分からない・どれでもない」。
# 「読み方」を 1 行書けば、判例になる（llint_precedent_build.sh が取り出す）。書かなくてもよい。
# 「どれでもない」を選ぶと、「どう答えてほしかったですか？」も聞く（wish）。不満が、その行とは別のところにあることがあるため（2026-12-19）。
# 書かなくてもよい。判例にはせず、憲法や AI への指示を直す材料として残すだけ。
# 選ぶ前に、AI のどのモデルが指摘したかは見せない。決めた件は、次から聞かない。「分からない」は、次にまた聞く。
# 答えは 1 つずつ <rulings.jsonl>（所有者だけが読める）に足す。追記だけ。質問と答えの文も入るので、公開しない。
# 画面は 127.0.0.1:<port> だけで開く（chrome.sh か、JibunDev の browser.sh があれば、それで開く）。ヒトが「終える」を押すか、画面を閉じるまで待つ。
# exit code: 0 = 全部に答えた・聞くことが無い、1 = 途中でやめた、2 = 誤り。
set -euo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
usage() {
  { echo "$BASENAME: $1"
    echo "usage: $BASENAME <cases.jsonl> <rulings.jsonl> <signer> <port>"
    echo "example: $BASENAME ~/.ghost_ask/cases.jsonl ~/.ghost_ask/rulings.jsonl kisaburo_y 8794"
    echo; awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 2
}
[ "$#" -eq 4 ] || usage "Wrong number of arguments"
[ -r "$1" ] || usage "Cannot read (no case has been recorded yet?): $1"
[ -n "$3" ] || usage "signer is empty"
case "$4" in ''|*[!0-9]*) usage "port must be a number: $4" ;; esac
{ echo "input : $1, rulings so far $2"
  echo "output: rulings appended to $2 (signer: $3)"
  echo "screen: http://127.0.0.1:$4/ (this PC only; nothing is sent outside)"; } >&2
umask 077
PYTHONPATH="$SCRIPT_DIR" exec python3 -B "$SCRIPT_DIR/llint_case_review.py" "$@"
