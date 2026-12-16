#!/bin/bash
# 文書の命題グラフ(stdin)を、世界モデル(.wm)の前提だけで検査し、飛躍と矛盾を挙げる。意味は 2 つのモデルに判定させる。
# 途中でヒトには聞かない。文書と世界モデルの文は LLM に送られる(送らずに済ませるなら llint_document_check.sh)。
#   leap: 前提だけでは結論を導けない推論。答えが <times> × 2 回のうち 1 回でも「導ける」でなければ挙げる。score = 導けなかった割合
#   contradiction: 同時には成り立たない組。score = 挙がった割合。半分に満たない組は数だけ知らせる
# 途中の答えは <work_dir> に残る。llint_derivation_ask_cached.sh と共用で、同じ問いは聞き直さない。
# exit code: 0 = 指摘なし、1 = 指摘あり、2 = 入力・引数の誤り、または LLM の答えが足りず検査しきれなかった。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 7 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <wm.jsonl[,more.wm.jsonl...]> <model_a> <model_b> <parallel> <times> <work_dir> <tsv|json> < document.jsonl"
    echo "example: $BASENAME examples/consultation_wait.wm.jsonl sonnet opus 8 3 _review/check tsv < _review/consultation_wait/chosen.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
wm="$1"; a="$2"; b="$3"; par="$4"; times="$5"; w="$6"; format="$7"
[ "$a" != "$b" ] || { echo "$BASENAME: the two models must differ" >&2; exit 2; }
[[ "$format" =~ ^(tsv|json)$ ]] || { echo "$BASENAME: Unknown format: $format" >&2; exit 2; }
mkdir -p "$w"
cat > "$w/doc.jsonl"
{
  echo "input : document (stdin), world model $wm"
  echo "output: issues on stdout ($format), work files in $w/"
  echo "sent to the LLM: the sentences of the document and of the world model (models: $a, $b)"
} >&2
incomplete=0
"$SCRIPT_DIR/llint_contradiction_find.sh" "$wm" "$a" "$b" "$par" 2 < "$w/doc.jsonl" > "$w/contradictions.jsonl" &
finder=$!
"$SCRIPT_DIR/llint_derivation_questions.sh" "$wm" doc < "$w/doc.jsonl" > "$w/q"
"$SCRIPT_DIR/llint_derivation_repeat.sh" "$times" < "$w/q" > "$w/qn"
: > "$w/qn.a"; : > "$w/qn.b"
if [ -s "$w/qn" ]; then
  "$SCRIPT_DIR/llint_derivation_ask_cached.sh" "$w/cache.jsonl" "$a" "$par" < "$w/qn" > "$w/qn.a" &
  asker=$!
  "$SCRIPT_DIR/llint_derivation_ask_cached.sh" "$w/cache.jsonl" "$b" "$par" < "$w/qn" > "$w/qn.b" || incomplete=1
  wait "$asker" || incomplete=1
fi
wait "$finder" || incomplete=1
cat "$w/qn.a" "$w/qn.b" | "$SCRIPT_DIR/llint_derivation_tally.sh" "$((times * 2))" > "$w/tally"
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_meaning_check.py" "$w/q" "$w/tally" "$w/contradictions.jsonl" "$format" "$incomplete"
