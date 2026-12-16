#!/bin/bash
# 見本の文書 1 つを、読み方を選ぶ → 足りない前提を選ぶ、まで続けて行う。部品をつなぐだけの手順。
# 読むもの: examples/<name>.md(本文)・.sonnet.sexpr(読み取り結果)・.wm.jsonl(世界モデル)
# 書くもの: _reading_log.jsonl・_premise_log.jsonl(ヒトの選択。追記だけ)、_review/<name>/(作業用。消してよい)・_review/<name>/report.html(結果の 1 枚)
# q で中断しても、同じコマンドをもう一度打てば続きから始まる。選び終えた所は問わない(「あとで」にした所は、また問う)。
# exit code: 0 = すべて答えた、1 = 中断、2 = 誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME <name> <signer>"
    echo "example: $BASENAME consultation_wait kisaburo_y"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
}
[ "$#" -eq 2 ] || usage "Wrong number of arguments"
name="$1"; signer="$2"
cd "$SCRIPT_DIR/.."
for f in "examples/$name.md" "examples/$name.sonnet.sexpr" "examples/$name.wm.jsonl"; do
  [ -f "$f" ] || usage "File not found: $f"
done
w="_review/$name"
mkdir -p "$w"
[ -f "$w/cache.jsonl" ] || [ ! -f _review/cache.jsonl ] || cp _review/cache.jsonl "$w/cache.jsonl"
title="$(head -n 1 "examples/$name.wm.jsonl" | python3 -c 'import json,sys; m=json.load(sys.stdin); print(m.get("title") or m["name"])')"
echo "調べる文章: $title" >&2
echo "$BASENAME: step 1/2 readings (choices go to _reading_log.jsonl, signer: $signer)" >&2
bin/llint_tree_split.sh connectives.tsv < "examples/$name.sonnet.sexpr" | bin/llint_source_attach.sh "examples/$name.md" > "$w/read.jsonl"
{
  bin/llint_reading_questions.sh opus < "$w/read.jsonl"
  bin/llint_link_propose.sh sonnet opus 2 < "$w/read.jsonl"
} > "$w/readings.jsonl"
bin/llint_reading_confirm.sh _reading_log.jsonl "$signer" < "$w/readings.jsonl"
touch _reading_log.jsonl
bin/llint_reading_apply.sh _reading_log.jsonl "$signer" < "$w/read.jsonl" > "$w/chosen.jsonl"
rc=0
echo "$BASENAME: step 2/2 premises (choices go to _premise_log.jsonl, signer: $signer). The first question takes a minute or two" >&2
bin/llint_premise_review.sh "examples/$name.wm.jsonl" _premise_log.jsonl "$signer" sonnet opus 4 3 "$w" < "$w/chosen.jsonl" || rc=$?
if [ -s "$w/history.jsonl" ] && [ -f _premise_log.jsonl ]; then
  bin/llint_report_build.sh "$title" _premise_log.jsonl "$signer" "$w/history.jsonl" > "$w/report.html"
  echo "$BASENAME: the result is in $w/report.html. Next: (cd $PWD/$w && explorer.exe report.html)" >&2
fi
exit "$rc"
