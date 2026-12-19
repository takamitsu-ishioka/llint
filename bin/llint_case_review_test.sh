#!/bin/bash
# llint_case_review.sh・llint_precedent_build.sh と、判例が写しに入るところの試験。ブラウザーの代わりに HTTP で答えを送る。LLM は使わない。
# 作業は一時フォルダーで行い、終わったら消す。exit code: 0 = 全部通った、1 = 落ちたものがある、2 = 引数の誤り。
set -uo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 0 ]; then echo "$BASENAME: no arguments" >&2; echo "usage: $BASENAME" >&2; exit 2; fi
W="$(mktemp -d)"; trap 'rm -r -- "$W"' EXIT
fails=0; ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails+1)); fi; }
python3 - > "$W/cases" <<'P'
import json
for a, r in (("答え一", "比べる"), ("答え一", "比べる"), ("答え二</script>", "記録を残す"), ("答え三", "比べる"), ("答え四", "消えた行")):
    print(json.dumps({"ts": "t", "question": "問い", "answer": a, "verdict": "split", "rule": r, "models": ["秘密のモデル"]}, ensure_ascii=False))
P
start() {
  P=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
  PATH=/usr/bin:/bin "$SCRIPT_DIR/llint_case_review.sh" "$W/cases" "$W/rulings" tester "$P" 2> "$W/err" & PID=$!
  for _ in $(seq 50); do grep -q 'Open: ' "$W/err" && break; sleep 0.1; done
  URL=$(grep -o 'http://[^ ]*t=[^ ]*' "$W/err"); TOK=${URL##*t=}; curl -s "$URL" > "$W/page"
}
post() { curl -s -o /dev/null -w '%{http_code}' --data-binary "$2" "http://127.0.0.1:$P$1"; }
id() { python3 -B -c 'import sys,json; sys.path.insert(0,sys.argv[1]); import llint_case_lib as l; print(l.case_id(json.loads(open(sys.argv[2]).read().splitlines()[int(sys.argv[3])])))' "$SCRIPT_DIR" "$W/cases" "$1"; }
say() { post /answer "{\"t\":\"$TOK\",\"id\":\"$1\",\"verdict\":\"$2\",\"reading\":\"$3\"}"; }
A=$(id 0); B=$(id 2); C=$(id 3); Z=$(id 4)

start
ok "the same case is asked once" 'grep -q "4 of 4 cases" "$W/err"'
ok "the page does not show which model pointed it out" 'grep -q 答え一 "$W/page" && ! grep -q -e 秘密のモデル -e split "$W/page"'
ok "a closing tag in an answer does not break the page" '[ "$(grep -c "</script>" "$W/page")" = 1 ]'
ok "wrong token: no page, no answer" '[ "$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:$P/?t=x")" = 404 ] && [ "$(post /answer "{\"t\":\"x\",\"id\":\"$A\",\"verdict\":\"fine\"}")" = 403 ]'
ok "unknown verdict and unknown case are refused" '[ "$(say "$A" yes x)" = 400 ] && [ "$(say nothing fine x)" = 400 ] && [ ! -e "$W/rulings" ]'
ok "a wish is taken only with none" '[ "$(post /answer "{\"t\":\"$TOK\",\"id\":\"$A\",\"verdict\":\"fine\",\"wish\":\"聞き返して\"}")" = 400 ] && [ ! -e "$W/rulings" ]'
say "$A" fine "読み方 甲" >/dev/null; say "$B" breaks "" >/dev/null; say "$C" unsure "迷った" >/dev/null; say "$Z" fine "読み方 丁" >/dev/null
post /finish "{\"t\":\"$TOK\"}" >/dev/null; wait $PID; rc=$?
ok "all answered: exit 0" '[ $rc = 0 ] && [ "$(wc -l < "$W/rulings")" = 4 ]'
ok "rulings are for the owner only" '[ "$(stat -c %a "$W/rulings")" = 600 ]'

start
ok "only the unsure one is asked again" 'grep -q "1 of 4 cases" "$W/err" && grep -q 答え三 "$W/page" && ! grep -q 答え一 "$W/page"'
ok "the earlier reading of the same row is shown" 'grep -q "読み方 甲" "$W/page"'
post /finish "{\"t\":\"$TOK\"}" >/dev/null; wait $PID; rc=$?
ok "stopped halfway: exit 1" '[ $rc = 1 ]'

start
post /answer "{\"t\":\"$TOK\",\"id\":\"$C\",\"verdict\":\"none\",\"reading\":\"\",\"wish\":\"聞き返して\"}" >/dev/null
post /finish "{\"t\":\"$TOK\"}" >/dev/null; wait $PID; rc=$?
ok "none with a wish is recorded and settles the case" '[ $rc = 0 ] && tail -1 "$W/rulings" | grep -q "\"wish\": \"聞き返して\"" && [ "$(grep -c wish "$W/rulings")" = 1 ] && grep -q "1 with a wish" "$W/err"'

"$SCRIPT_DIR/llint_precedent_build.sh" < "$W/rulings" > "$W/prec" 2>/dev/null
ok "only settled cases with a reading become precedents" '[ "$(wc -l < "$W/prec")" = 2 ]'
ok "question and answer do not go out" '! grep -q -e 問い -e 答え -e 秘密 -e 聞き返して "$W/prec"'
sed -n 1p "$W/rulings" | sed 's/読み方 甲/読み方 乙/' > "$W/again"
ok "a second ruling replaces the first" 'cat "$W/rulings" "$W/again" | "$SCRIPT_DIR/llint_precedent_build.sh" 2>/dev/null | { r=$(cat); [[ $r == *乙* && $r != *甲* ]]; }'

# 写しに入るか。命題 2 つの小さな憲法で確かめる
mkdir "$W/cache"; printf -- '- 比べる\n- 記録を残す\n' > "$W/CLAUDE.md"
python3 -B - "$SCRIPT_DIR" "$W" <<'P'
import json, sys; sys.path.insert(0, sys.argv[1]); from llint_review_lib import sha
t = {"a": "比べる", "b": "記録を残す"}; j = lambda r: json.dumps(r, ensure_ascii=False) + "\n"
open(sys.argv[2] + "/wm", "w").write(j({"kind": "meta", "name": "n", "signed_by": "tester"}) + "".join(j({"kind": "prop", "id": i, "text": x}) for i, x in t.items()))
open(sys.argv[2] + "/acc", "w").write("".join(j({"id": i, "signer": "tester", "text": x, "sha256": sha(x), "answer": "ok"}) for i, x in t.items()))
P
issue() { "$SCRIPT_DIR/llint_cache_issue.sh" "$W/CLAUDE.md" "$W/wm" "$W/acc" "$1" m1 m2 "$W/cache" 2> "$W/err"; }
ok "issued without precedents" 'issue /dev/null && [ ! -s "$W/cache/constitution.precedents.jsonl" ]'
ok "issued with precedents; one for a row that is gone is left out" 'issue "$W/prec" && grep -q 甲 "$W/cache/constitution.precedents.jsonl" && ! grep -q 丁 "$W/cache/constitution.precedents.jsonl" && grep -q "left out: 消えた行" "$W/err"'
ok "the issued copy passes" '"$SCRIPT_DIR/llint_cache_check.sh" "$W/cache" 2>/dev/null'
echo '{}' >> "$W/cache/constitution.precedents.jsonl"
ok "a changed precedent does not pass" '! "$SCRIPT_DIR/llint_cache_check.sh" "$W/cache" 2>/dev/null'
echo '{"rule":"比べる","verdict":"fine","reading":""}' > "$W/bad"
ok "a precedent without a signer or reading is refused" '! issue "$W/bad"'
ok "wrong arguments: exit 2" '"$SCRIPT_DIR/llint_case_review.sh" a b </dev/null >/dev/null 2>&1; [ $? = 2 ]'

[ "$fails" = 0 ] && { echo "$BASENAME: all passed" >&2; exit 0; }
echo "$BASENAME: $fails failed. Next: read the FAIL lines" >&2; exit 1
