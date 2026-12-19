#!/bin/bash
# llint_choice_review.sh の試験。ブラウザーの代わりに HTTP で答えを送る。何も外に出さない。
# 作業は一時フォルダーで行い、終わったら消す。exit code: 0 = 全部通った、1 = 落ちたものがある、2 = 引数の誤り。
set -uo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 0 ]; then echo "$BASENAME: no arguments" >&2; echo "usage: $BASENAME" >&2; exit 2; fi
W="$(mktemp -d)"; trap 'rm -r -- "$W"' EXIT
fails=0; ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails+1)); fi; }
cat > "$W/in" <<'J'
{"title": "試験", "items": [{"id": "a", "place": "一", "before": "元", "mine": "私</script>", "theirs": "相手"}, {"id": "b", "place": "二", "before": null, "mine": null, "theirs": "足した"}]}
J
start() {
  P=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])'); : > "$W/err"
  PATH=/usr/bin:/bin "$SCRIPT_DIR/llint_choice_review.sh" "$W/log" tester "$P" < "$W/in" > "$W/out" 2> "$W/err" & PID=$!
  for _ in $(seq 50); do grep -q 'Open: ' "$W/err" && break; sleep 0.1; done
  URL=$(grep -o 'http://[^ ]*t=[^ ]*' "$W/err"); TOK=${URL##*t=}; curl -s "$URL" > "$W/page"
}
post() { curl -s -o /dev/null -w '%{http_code}' --data-binary "{\"t\":\"${3-$TOK}\"${2:+,$2}}" "http://127.0.0.1:$P$1"; }
start
ok "both texts are on the page, and a closing tag does not break it" 'grep -q 相手 "$W/page" && [ "$(grep -c "</script>" "$W/page")" = 1 ]'
ok "wrong token: no page, no answer" '[ "$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:$P/?t=x")" = 404 ] && [ "$(post /answer "\"id\":\"a\",\"choice\":\"mine\"" x)" = 403 ]'
ok "unknown choice, unknown row, own without a text, a text without own: refused" '[ "$(post /answer "\"id\":\"a\",\"choice\":\"yes\"")$(post /answer "\"id\":\"z\",\"choice\":\"mine\"")$(post /answer "\"id\":\"a\",\"choice\":\"own\",\"text\":\" \"")$(post /answer "\"id\":\"a\",\"choice\":\"mine\",\"text\":\"x\"")" = 400400400400 ] && [ ! -e "$W/log" ]'
post /answer '"id":"a","choice":"own","text":"x\ty\nz"' >/dev/null; post /finish >/dev/null; wait $PID; rc=$?
ok "stopped with one left: exit 1, the answer is kept, on one line" '[ $rc = 1 ] && grep -q "\"text\": \"x y z\"" "$W/log" && cmp -s "$W/log" "$W/out"'
start; post /answer '"id":"a","choice":"mine"' >/dev/null; post /answer '"id":"b","choice":"none"' >/dev/null; post /closed >/dev/null; wait $PID; rc=$?
ok "closed after answering all: exit 0" '[ $rc = 0 ] && [ "$(wc -l < "$W/out")" = 2 ]'
echo '{"title":"x","items":[]}' | "$SCRIPT_DIR/llint_choice_review.sh" "$W/log" tester 1 2>/dev/null; ok "nothing to choose: exit 0" "[ $? = 0 ]"
echo '{"items":[{"id":"a"}]}' | "$SCRIPT_DIR/llint_choice_review.sh" "$W/log" tester 1 2>/dev/null; ok "broken input: exit 2" "[ $? = 2 ]"
if [ "$fails" = 0 ]; then echo "$BASENAME: all passed" >&2; else echo "$BASENAME: $fails failed" >&2; exit 1; fi
