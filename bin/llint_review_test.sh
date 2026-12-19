#!/bin/bash
# llint_review.sh と llint_review_status.sh の試験。ブラウザーの代わりに HTTP で答えを送る。何も外に出さない。
# 作業は一時フォルダーで行い、終わったら消す。exit code: 0 = 全部通った、1 = 落ちたものがある。
set -uo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 0 ]; then echo "$BASENAME: no arguments" >&2; echo "usage: $BASENAME" >&2; exit 2; fi
W="$(mktemp -d)"; trap 'rm -r -- "$W"' EXIT
fails=0; pass() { echo "ok   $1"; }; fail() { echo "FAIL $1"; fails=$((fails+1)); }
cat > "$W/doc.json" <<'J'
{"title": "試験", "props": {"a": {"kind": "rule", "text": "比べる"}, "b": {"kind": "fact", "text": "一つの物差しは不確かである"}, "c": {"kind": "rule", "text": "記録を残す"}},
 "sections": [{"name": "一", "ids": ["a", "b"]}, {"name": "二", "ids": ["c"]}], "supports": {"a": ["b"]}}
J
port() { python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])'; }
start() {  # 画面の道具を後ろで動かし、URL を待つ
  P=$(port); PATH=/usr/bin:/bin "$SCRIPT_DIR/llint_review.sh" "$W/log.jsonl" tester "$P" < "$1" > "$W/out" 2> "$W/err" & PID=$!
  for _ in $(seq 50); do grep -q 'Open: ' "$W/err" && break; sleep 0.1; done
  URL=$(grep -o 'http://[^ ]*' "$W/err" | tail -1); TOK=${URL##*t=}
}
post() { python3 - "$P" "$1" "$2" <<'P'
import json, sys, urllib.request
req = urllib.request.Request(f"http://127.0.0.1:{sys.argv[1]}{sys.argv[2]}", data=sys.argv[3].encode(), headers={"Content-Type": "application/json"})
try: print(urllib.request.urlopen(req).status)
except urllib.error.HTTPError as e: print(e.code)
P
}

# 1. 初めて: 3 つとも new。a を認め、b を直し、c は「あとで」。全部に答えて終える → 0
start "$W/doc.json"
[ "$(curl -s -o /dev/null -w '%{http_code}' "$URL")" = 200 ] && pass "page is served" || fail "page is served"
[ "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$P/?t=wrong")" = 404 ] && pass "wrong token: no page" || fail "wrong token: no page"
[ "$(post /answer '{"t":"wrong","id":"a","answer":"ok"}')" = 403 ] && pass "wrong token: no answer" || fail "wrong token: no answer"
[ "$(post /answer "{\"t\":\"$TOK\",\"id\":\"b\",\"answer\":\"fix\",\"new_text\":\"一つの物差しは不確かである\"}")" = 400 ] && pass "fix must change the text" || fail "fix must change the text"
post /answer "{\"t\":\"$TOK\",\"id\":\"a\",\"answer\":\"ok\"}" >/dev/null
post /answer "{\"t\":\"$TOK\",\"id\":\"b\",\"answer\":\"fix\",\"new_text\":\"一つの物差しだけでは不確かである\"}" >/dev/null
post /answer "{\"t\":\"$TOK\",\"id\":\"c\",\"answer\":\"later\"}" >/dev/null
post /finish "{\"t\":\"$TOK\"}" >/dev/null; wait $PID; rc=$?
[ "$rc" = 0 ] && pass "finish after answering all: exit 0" || fail "finish after answering all: exit 0 (got $rc)"
[ "$(wc -l < "$W/out")" = 3 ] && [ "$(wc -l < "$W/log.jsonl")" = 3 ] && pass "3 answers to stdout and the log" || fail "3 answers to stdout and the log"

# 2. 状態: a は ok、b は（一覧がまだ直っていないので）changed、c は new
"$SCRIPT_DIR/llint_review_status.sh" "$W/log.jsonl" < "$W/doc.json" > "$W/st" 2>/dev/null; rc=$?
[ "$rc" = 1 ] && [ "$(cut -f1,2 "$W/st" | tr '\t\n' ':,')" = "a:ok,b:changed,c:new," ] && pass "status before applying the fix" || fail "status before applying the fix: $(cat "$W/st")"

# 3. 一覧を直した文に替えると、b は ok になる（直したのはヒトなので、認めたとみなす）
sed 's/一つの物差しは不確かである/一つの物差しだけでは不確かである/' "$W/doc.json" > "$W/doc2.json"
"$SCRIPT_DIR/llint_review_status.sh" "$W/log.jsonl" < "$W/doc2.json" > "$W/st" 2>/dev/null
[ "$(cut -f1,2 "$W/st" | tr '\t\n' ':,')" = "a:ok,b:ok,c:new," ] && pass "a fixed text counts as accepted" || fail "a fixed text counts as accepted: $(cat "$W/st")"

# 4. 2 回目: 聞くのは c だけ。認めた a は聞かない。途中でやめる → 1
start "$W/doc2.json"
grep -q '1 of 3 to ask' "$W/err" && pass "asks only what is not accepted" || fail "asks only what is not accepted: $(cat "$W/err")"
[ "$(post /answer "{\"t\":\"$TOK\",\"id\":\"a\",\"answer\":\"ok\"}")" = 400 ] && pass "cannot answer an accepted one" || fail "cannot answer an accepted one"
post /abort "{\"t\":\"$TOK\"}" >/dev/null; wait $PID; rc=$?
[ "$rc" = 1 ] && pass "abort: exit 1" || fail "abort: exit 1 (got $rc)"

# 4b. 全部（c だけ）に答えてから、「終える」を押さずに画面を閉じる → 0（答えは「あとで」なので、c はまだ認めていない）
start "$W/doc2.json"; post /answer "{\"t\":\"$TOK\",\"id\":\"c\",\"answer\":\"later\"}" >/dev/null; post /closed "{\"t\":\"$TOK\"}" >/dev/null; wait $PID; rc=$?
[ "$rc" = 0 ] && pass "closed after answering all: exit 0" || fail "closed after answering all: exit 0 (got $rc)"
# 4c. 答えずに閉じる → 1
start "$W/doc2.json"; post /closed "{\"t\":\"$TOK\"}" >/dev/null; wait $PID; rc=$?
[ "$rc" = 1 ] && pass "closed with one left: exit 1" || fail "closed with one left: exit 1 (got $rc)"

# 4d. 見るだけの HTML: 命題が載り、印が付き、秘密の合言葉も答えの記録も無い
L0="$(sha256sum < "$W/log.jsonl")"; "$SCRIPT_DIR/llint_view.sh" "$W/log.jsonl" < "$W/doc2.json" > "$W/view.html" 2> "$W/verr"
grep -q '"view": true' "$W/view.html" && grep -q 記録を残す "$W/view.html" && grep -q '"token": ""' "$W/view.html" && grep -q '3 propositions, 1 not accepted' "$W/verr" && [ "$(sha256sum < "$W/log.jsonl")" = "$L0" ] && pass "view only: a page, and no record" || fail "view only: a page, and no record: $(cat "$W/verr")"

# 5. 3 回目: c を認めると、全部 ok（exit 0）。全部 ok なら、画面を開かずに exit 0
start "$W/doc2.json"; post /answer "{\"t\":\"$TOK\",\"id\":\"c\",\"answer\":\"ok\"}" >/dev/null; post /finish "{\"t\":\"$TOK\"}" >/dev/null; wait $PID
"$SCRIPT_DIR/llint_review_status.sh" "$W/log.jsonl" < "$W/doc2.json" >/dev/null 2>&1 && pass "all accepted: status exit 0" || fail "all accepted: status exit 0"
PATH=/usr/bin:/bin "$SCRIPT_DIR/llint_review.sh" "$W/log.jsonl" tester "$(port)" < "$W/doc2.json" >/dev/null 2>&1 && pass "nothing to ask: exit 0 at once" || fail "nothing to ask: exit 0 at once"

# 6. 引数の誤り → 2
"$SCRIPT_DIR/llint_review.sh" a b < /dev/null >/dev/null 2>&1; [ $? = 2 ] && pass "wrong arguments: exit 2" || fail "wrong arguments: exit 2"

[ "$fails" = 0 ] && { echo "$BASENAME: all passed" >&2; exit 0; }
echo "$BASENAME: $fails failed. Next: read the FAIL lines" >&2; exit 1
