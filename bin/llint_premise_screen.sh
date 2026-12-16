#!/bin/bash
# LLM 2 つの答え(stdin)から足りない前提の候補を取り出し、提案したのとは別のモデルにふるいの問いを答えさせる。部品をつなぐだけの手順。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 5 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <cache.jsonl> <model_a> <model_b> <parallel> <per_model> < answers_of_both_models.jsonl > screened.jsonl"
    echo "example: $BASENAME _review/cache.jsonl sonnet opus 4 2 < answers.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
cache="$1"; a="$2"; b="$3"; par="$4"; per="$5"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/answers"
for pair in "$a $b" "$b $a"; do
  read -r from to <<< "$pair"
  python3 -c 'import json, sys; [sys.stdout.write(l) for l in sys.stdin if json.loads(l)["model"] == sys.argv[1]]' "$from" < "$tmp/answers" \
    | "$SCRIPT_DIR/llint_premise_candidates.sh" "$per" > "$tmp/q"
  [ -s "$tmp/q" ] || continue
  "$SCRIPT_DIR/llint_derivation_ask_cached.sh" "$cache" "$to" "$par" < "$tmp/q" \
    || echo "$BASENAME: WARNING some screening questions got no valid answer from $to" >&2
done
