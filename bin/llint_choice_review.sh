#!/bin/bash
# 同じ行について、自分の文と、相手の新しい文を並べて見せ、ヒトに選んでもらう（JSON、stdin）。
# 選択肢は「自分の文のまま・新しい文にする・自分で書く・あとで・どれでもない」。選ぶ前に AI の推奨は見せない。
# 1 つ答えるたびに <answers.jsonl> に足す（追記だけ）。この回の答えは stdout にも出す。一覧を書き換えるのは、呼んだ側。
# 入力の JSON: {"title", "items": [{"id", "place", "before": 元の文, "mine": 自分の文, "theirs": 新しい文}]}。文が null なら、その行が無いこと。
# 答えの 1 行: {"ts", "signer", "id", "choice": mine|theirs|own|later|none, "text"（own で書いた文）, "before", "mine", "theirs"}
# 画面は 127.0.0.1:<port> だけで開く（chrome.sh か、JibunDev の browser.sh があれば、それで開く）。ヒトが「終える」を押すか、画面を閉じるまで待つ。
# exit code: 0 = 全部に答えた・聞くことが無い、1 = 途中でやめた、2 = 誤り。
set -euo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
usage() {
  { echo "$BASENAME: $1"
    echo "usage: $BASENAME <answers.jsonl> <signer> <port> < choices.json"
    echo "example: $BASENAME choices.jsonl taro 8795 < choices.json"
    echo; awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 2
}
[ "$#" -eq 3 ] || usage "Wrong number of arguments"
[ ! -t 0 ] || usage "No input on stdin"
[ -n "$2" ] || usage "signer is empty"
case "$3" in ''|*[!0-9]*) usage "port must be a number: $3" ;; esac
{ echo "input : choices (stdin)"
  echo "output: answers appended to $1 (signer: $2), and to stdout"
  echo "screen: http://127.0.0.1:$3/ (this PC only; nothing is sent outside)"; } >&2
exec python3 -I -B "$SCRIPT_DIR/llint_choice_review.py" "$@"
