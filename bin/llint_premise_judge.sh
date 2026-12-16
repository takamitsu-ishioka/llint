#!/bin/bash
# いま認めている前提で、まだ通っていない推論を判定し直し、集計を <work_dir> の tallies.jsonl と history.jsonl に足す。部品をつなぐだけの手順。
# 判定は 2 つのモデルに <times> 回ずつ聞き、全部が「導ける」の推論だけが通る(答えは揺れるため)。
# 入力は <work_dir>/doc.jsonl(文書の命題グラフ)。同じ <work_dir> で同時に 2 つ動かさないこと。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 9 ] || [ ! -f "$9/doc.jsonl" ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or <work_dir>/doc.jsonl not found"
    echo "usage: $BASENAME <wm.jsonl> <log.jsonl> <signer> <session> <model_a> <model_b> <parallel> <times> <work_dir>"
    echo "example: $BASENAME examples/consultation_wait.wm.jsonl _premise_log.jsonl kisaburo_y 2026-12-16T10:00:00 sonnet opus 8 3 _review/consultation_wait"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
wm="$1"; log="$2"; signer="$3"; session="$4"; a="$5"; b="$6"; par="$7"; times="$8"; w="$9"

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

questions > "$w/q"
[ ! -s "$w/q" ] || judge
