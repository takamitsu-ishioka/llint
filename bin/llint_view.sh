#!/bin/bash
# 命題の一覧（JSON、stdin）を、眺めるための 1 枚の HTML にして stdout に出す。答えるボタンは無く、何も記録しない。
# 見た目は、命題を認める画面（llint_review.sh）と同じ。認めた・変わった・新しい、の印は <answers.jsonl> から付ける。入力の JSON も同じ。
# 待ち受けをしないので、閉じ忘れても何も残らない。外からは何も読み込まない。
set -euo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
if [ "$#" -ne 1 ] || [ -t 0 ]; then
  { echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <answers.jsonl> < document.json > view.html"
    echo "example: $BASENAME constitution.accept.jsonl < constitution.review.json > view.html"
    echo; awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 -B -c '
import json, sys, llint_review_lib as lib
doc = json.load(sys.stdin)
st = lib.statuses(doc, lib.load_log(sys.argv[1]))
data = dict(doc, view=True, signer="", token="", status={p: s[0] for p, s in st.items()}, prev={p: s[1] for p, s in st.items() if s[1]})
page = open(sys.argv[2], encoding="utf-8").read().replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
sys.stdout.reconfigure(encoding="utf-8"); sys.stdout.write(page)
print(f"llint_view: {len(st)} propositions, {sum(s[0] != "ok" for s in st.values())} not accepted. Next: open the HTML in a browser", file=sys.stderr)' "$1" "$SCRIPT_DIR/llint_review.html"
