#!/bin/bash
# 文書(命題グラフ, stdin)の推論に足りない前提を LLM 2 つに挙げさせ、ヒトに端末で問い、判断をログに残す。部品をつなぐだけの手順。
# 判定は 2 つのモデルに <times> 回ずつ聞き、全部が「導ける」のときだけ通す(答えは揺れるため)。
# 1 件認めるたびに、残りの推論をその前提込みで問い直す。通った推論の候補は、もう問わない。
# 作業用の表は <work_dir> に残る。LLM の答えも cache.jsonl に残り、再開したとき同じ問いは聞き直さない。.wm はログから llint_premise_wm.sh で作り直せる。
# 問い直しごとの集計は history.jsonl に足していく(llint_report_build.sh が読む)。
# exit code: 0 = すべて答えた、1 = 中断、2 = 誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 8 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <wm.jsonl> <log.jsonl> <signer> <model_a> <model_b> <parallel> <times> <work_dir> < document_propositions.jsonl"
    echo "example: $BASENAME examples/consultation_wait.wm.jsonl _premise_log.jsonl kisaburo_y sonnet opus 4 3 _review < doc.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
wm="$1"; log="$2"; signer="$3"; a="$4"; b="$5"; par="$6"; times="$7"; w="$8"
[ -f "$wm" ] || { echo "$BASENAME: World model not found: $wm" >&2; exit 2; }
[ "$a" != "$b" ] || { echo "$BASENAME: the two models must differ" >&2; exit 2; }
mkdir -p "$w"
cat > "$w/doc.jsonl"
session="$(TZ=Asia/Tokyo date '+%Y-%m-%dT%H:%M:%S')"
{
  echo "input : document (stdin), world model $wm"
  echo "output: decisions appended to $log (signer: $signer), work files in $w/"
  echo "sent to Anthropic: the premises and the inferences of the document (models: $a, $b)"
} >&2

ask() {  # $1 = モデル、$2 = 問い、$3 = 答え。一部の答えが得られなくても続ける(欠けた分は通らなかった扱い)。全滅なら止める
  "$SCRIPT_DIR/llint_derivation_ask_cached.sh" "$w/cache.jsonl" "$1" "$par" < "$2" > "$3" \
    || echo "$BASENAME: WARNING some questions got no valid answer from $1" >&2
  [ -s "$3" ] || { echo "$BASENAME: $1 answered nothing. Next: check claude CLI auth/network/usage limit and rerun." >&2; return 1; }
}
questions() {  # 認めた前提があれば足して問いを作り、まだ通っていない推論だけを残す
  local wms="$wm"
  if [ -s "$log" ] && "$SCRIPT_DIR/llint_premise_wm.sh" accepted "$signer" < "$log" > "$w/accepted.wm" 2>/dev/null; then
    printf '(LOAD ("%s"))\n(SHOW)\n' "$w/accepted.wm" | "$SCRIPT_DIR/llint_wm_serve.sh" | tail -n 1 \
      | "$SCRIPT_DIR/llint_wm_records.sh" > "$w/accepted.wm.jsonl" 2>/dev/null
    wms="$wm,$w/accepted.wm.jsonl"
  fi
  "$SCRIPT_DIR/llint_derivation_questions.sh" "$wms" doc < "$w/doc.jsonl" | "$SCRIPT_DIR/llint_premise_open.sh" "$w/tallies.jsonl"
}
judge() {  # いまの問いを 2 つのモデルに <times> 回ずつ聞き、数える。全部が「導ける」の推論だけが通る
  "$SCRIPT_DIR/llint_derivation_repeat.sh" "$times" < "$w/q" > "$w/qn"
  ask "$a" "$w/qn" "$w/qn.a" &
  local pid=$! rc=0
  ask "$b" "$w/qn" "$w/qn.b" || rc=1
  wait "$pid" || rc=1
  [ "$rc" -eq 0 ] || exit 2
  cat "$w/qn.a" "$w/qn.b" | "$SCRIPT_DIR/llint_derivation_tally.sh" "$((times * 2))" > "$w/tally"
  cat "$w/tally" >> "$w/tallies.jsonl"
  python3 -c 'import json,sys
for l in sys.stdin: print(json.dumps({"run": sys.argv[1], **json.loads(l)}, ensure_ascii=False))' "$session" < "$w/tally" >> "$w/history.jsonl"
}

: > "$w/tallies.jsonl"
questions > "$w/q"
judge
cat "$w/qn.a" "$w/qn.b" | "$SCRIPT_DIR/llint_premise_screen.sh" "$w/cache.jsonl" "$a" "$b" "$par" 2 > "$w/screened"

while true; do
  rc=0
  "$SCRIPT_DIR/llint_premise_open.sh" "$w/tallies.jsonl" < "$w/screened" \
    | "$SCRIPT_DIR/llint_premise_confirm.sh" "$log" "$signer" "$session" "$a" "$b" "$w/cache.jsonl" || rc=$?
  [ "$rc" -eq 3 ] || break
  questions > "$w/q"
  [ -s "$w/q" ] || { rc=0; break; }
  judge
done
python3 -c '
import json, sys
t = {}
for l in sys.stdin:
    r = json.loads(l)
    if not t.get(r["id"], {}).get("passed"): t[r["id"]] = r
for r in t.values(): print("%s  %d/%d  %s -> %s" % ("passed" if r["passed"] else "open  ", r["yes"], r["total"], r["x"], r["y"]), file=sys.stderr)
' < "$w/tallies.jsonl"
echo "$BASENAME: done. Next: $SCRIPT_DIR/llint_premise_wm.sh <name> $signer < $log" >&2
exit "$rc"
