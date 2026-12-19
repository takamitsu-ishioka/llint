#!/bin/bash
# 命題の一覧（JSON、stdin）を、エクスプローラーの形の画面（左に木、右に中身）でヒトに見せ、まだ認めていない命題に答えてもらう。
# 答えは「認める・直す・あとで・どれでもない」。1 つ答えるたびに <answers.jsonl> に足す（追記だけ。途中でやめても残る）。
# 前に認めた文のままの命題は聞かない。直した命題は、前に認めた文との違いを見せる。選ぶ前に AI の推奨は見せない。
# 画面は 127.0.0.1:<port> だけで開く（chrome.sh か、JibunDev の browser.sh があれば、それで開く）。ヒトが「終える」か「途中でやめる」を押すまで待つ。
# stdout: この回の答え（JSON Lines）。exit code: 0 = まだの命題に全部答えた、1 = 途中でやめた、2 = 誤り。
# 入力の JSON: {"title", "props": {id: {"kind": rule|fact|permit, "text", "see"}}, "sections": [{"name", "ids"}], "supports": {id: [理由の id]}}
set -euo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 3 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <answers.jsonl> <signer> <port> < document.json"
    echo "example: $BASENAME constitution.accept.jsonl kisaburo_y 8793 < constitution.review.json"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
case "$3" in ''|*[!0-9]*) echo "$BASENAME: port must be a number: $3" >&2; exit 2 ;; esac
{
  echo "input : document (stdin), answers so far $1"
  echo "output: answers appended to $1 (signer: $2), this session's answers to stdout"
  echo "screen: http://127.0.0.1:$3/ (this PC only; nothing is sent outside)"
} >&2
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_review.py" "$1" "$2" "$3"
