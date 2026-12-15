#!/bin/bash
# 文書(命題グラフ, stdin)の推論に足りない前提を LLM 2 つに挙げさせ、ヒトに端末で問い、判断をログに残す。部品をつなぐだけの手順。
# 1 件認めるたびに、残りの推論をその前提込みで問い直す。通った推論の候補は、もう問わない。
# 作業用の表は <work_dir> に残る。.wm はログから llint_premise_wm.sh で作り直せる。
# exit code: 0 = すべて答えた、1 = 中断、2 = 誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 7 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <wm.jsonl> <log.jsonl> <signer> <model_a> <model_b> <parallel> <work_dir> < document_propositions.jsonl"
    echo "example: $BASENAME examples/consultation_wait.wm.jsonl _premise_log.jsonl kisaburo_y sonnet opus 4 _review < doc.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
wm="$1"; log="$2"; signer="$3"; a="$4"; b="$5"; par="$6"; w="$7"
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
  "$SCRIPT_DIR/llint_derivation_ask.sh" "$1" "$par" < "$2" > "$3" \
    || echo "$BASENAME: WARNING some questions got no valid answer from $1" >&2
  [ -s "$3" ] || { echo "$BASENAME: $1 answered nothing. Next: check claude CLI auth/network and rerun." >&2; return 1; }
}
ask_both() {  # $1 = 問いのファイル。答えは $1.a と $1.b
  ask "$a" "$1" "$1.a" &
  local pid=$! rc=0
  ask "$b" "$1" "$1.b" || rc=1
  wait "$pid" || rc=1
  [ "$rc" -eq 0 ] || exit 2
}
questions() {  # 認めた前提があれば足して問いを作り、まだ通っていない推論だけを残す
  local wms="$wm"
  if [ -s "$log" ] && "$SCRIPT_DIR/llint_premise_wm.sh" accepted "$signer" < "$log" > "$w/accepted.wm" 2>/dev/null; then
    printf '(LOAD ("%s"))\n(SHOW)\n' "$w/accepted.wm" | "$SCRIPT_DIR/llint_wm_serve.sh" | tail -n 1 \
      | "$SCRIPT_DIR/llint_wm_records.sh" > "$w/accepted.wm.jsonl" 2>/dev/null
    wms="$wm,$w/accepted.wm.jsonl"
  fi
  "$SCRIPT_DIR/llint_derivation_questions.sh" "$wms" doc < "$w/doc.jsonl" | "$SCRIPT_DIR/llint_premise_open.sh" "$w/passed.txt" drop
}
judge() {  # $1 = 問いのファイル。2 つとも「導ける」なら通す。割れたら 1 度だけ問い直し、それでも割れたら split.txt に残す
  ask_both "$1"
  "$SCRIPT_DIR/llint_premise_open.sh" "$1.b" pass < "$1.a" >> "$w/passed.txt"
  "$SCRIPT_DIR/llint_premise_open.sh" "$1.b" split < "$1.a" > "$w/again"
  : > "$w/split.txt"
  [ -s "$w/again" ] || return 0
  echo "$BASENAME: the two models disagree on $(wc -l < "$w/again") inference(s); asking both once more" >&2
  ask_both "$w/again"
  "$SCRIPT_DIR/llint_premise_open.sh" "$w/again.b" pass < "$w/again.a" >> "$w/passed.txt"
  "$SCRIPT_DIR/llint_premise_open.sh" "$w/again.b" split < "$w/again.a" \
    | python3 -c 'import json, sys; [print(json.loads(l)["id"]) for l in sys.stdin]' > "$w/split.txt"
}

: > "$w/passed.txt"
questions > "$w/q"
judge "$w/q"
"$SCRIPT_DIR/llint_premise_candidates.sh" < "$w/q.a" > "$w/ca"
"$SCRIPT_DIR/llint_premise_candidates.sh" < "$w/q.b" > "$w/cb"
# 提案したのとは別のモデルに、ふるいの問いを答えさせる
: > "$w/screened"
if [ -s "$w/ca" ]; then ask "$b" "$w/ca" "$w/ca.b" || exit 2; cat "$w/ca.b" >> "$w/screened"; fi
if [ -s "$w/cb" ]; then ask "$a" "$w/cb" "$w/cb.a" || exit 2; cat "$w/cb.a" >> "$w/screened"; fi

while true; do
  rc=0
  "$SCRIPT_DIR/llint_premise_open.sh" "$w/passed.txt" drop < "$w/screened" \
    | "$SCRIPT_DIR/llint_premise_open.sh" "$w/split.txt" mark \
    | "$SCRIPT_DIR/llint_premise_confirm.sh" "$log" "$signer" "$session" "$a" || rc=$?
  [ "$rc" -eq 3 ] || break
  questions > "$w/q"
  [ -s "$w/q" ] || { rc=0; break; }
  judge "$w/q"
done
echo "$BASENAME: $(wc -l < "$w/passed.txt") inference(s) now follow from the premises. Next: $SCRIPT_DIR/llint_premise_wm.sh <name> $signer < $log" >&2
exit "$rc"
