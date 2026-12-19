#!/bin/bash
# ヒトの決定（llint_case_review.sh の rulings.jsonl、stdin）から、判例だけを取り出して stdout に出す（JSON Lines）。LLM は使わない。
# 判例 = 「背いている」「背いていない」と決め、読み方を書いた件。1 行: {"case", "ts", "signer", "rule", "verdict": breaks|fine, "reading"}
# 質問と答えの文は入れない。読み方はヒトが書いた文のまま。公開する前に、名前などが無いかをヒトが読む。
# 同じ件を決め直したら、最後の決定だけが生きる。
# 使い道: llint_cache_issue.sh に渡すと写しに入り、次から llint_answer_check.sh がこの読み方に従う。
set -euo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
if [ "$#" -ne 0 ] || [ -t 0 ]; then
  { echo "$BASENAME: Takes no arguments, and needs stdin"
    echo "usage: $BASENAME < rulings.jsonl > precedents.jsonl"
    echo "example: $BASENAME < ~/.ghost_ask/rulings.jsonl > constitution/constitution.precedents.jsonl"
    echo; awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 -B -c '
import json, sys, llint_case_lib as lib
try: live = lib.alive([json.loads(l) for l in sys.stdin if l.strip()])
except (ValueError, KeyError, TypeError) as ex:
    print(f"llint_precedent_build: broken record: {ex!r}. Next: fix the rulings file", file=sys.stderr); sys.exit(2)
out = [r for r in live.values() if r["verdict"] in ("breaks", "fine") and r["reading"]]
for r in out: print(json.dumps({k: r[k] for k in ("case", "ts", "signer", "rule", "verdict", "reading")}, ensure_ascii=False))
print(f"llint_precedent_build: {len(live)} settled, {len(out)} precedents. Next: read them, then issue the copy with llint_cache_issue.sh", file=sys.stderr)'
