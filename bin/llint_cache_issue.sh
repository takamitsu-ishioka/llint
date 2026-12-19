#!/bin/bash
# 世界モデル(憲法)の写しを、ほかの主体(Ghost など)に渡すために発行する。渡す前に、全部の行をヒトが認めているかを確かめる。LLM は使わない。
# 確かめること: (1) .wm に署名者がいる (2) .wm の命題が全部、答えの記録(accept.jsonl)で今の文のまま認められている
#   (3) 文章(CLAUDE.md)の箇条書きの行が全部、認められた文である (4) .wm の命題が全部、文章に載っている
# <precedents.jsonl> はヒトが決めた判例（llint_precedent_build.sh の出力。まだ無ければ /dev/null）。
#   判例の行が今の憲法に無ければ（文が変わった・消えた）、その判例は写しに入れず、stderr に並べる。
#   見出しと「例: 」の行には署名が無い。数だけ stderr に出す。
# <cache_dir>(既にあるフォルダー)に、文章・.wm・判例・印(llint_issue.json)・この LLint への link(llint_bin)を書く。
# 写しはキャッシュで、正本は署名した一覧。正本を変えたら発行し直す。
# <model_a> <model_b> は、写しを読んだ主体の答えを llint_answer_check.sh が照らすときに使う 2 つのモデル。
# exit code: 0 = 発行した、1 = 認められていない行があり発行しない、2 = 入力・引数の誤り。
set -euo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
usage() {
  { echo "$BASENAME: $1"
    echo "usage: $BASENAME <CLAUDE.md> <wm.jsonl> <accept.jsonl> <precedents.jsonl> <model_a> <model_b> <cache_dir> [--dry-run]"
    echo "example: $BASENAME constitution/CLAUDE.md constitution/constitution.wm.jsonl constitution/constitution.accept.jsonl constitution/constitution.precedents.jsonl sonnet opus ~/.ghost_constitution --dry-run"
    echo; awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
}
dry=0
if [ "$#" -eq 8 ] && [ "$8" = --dry-run ]; then dry=1; elif [ "$#" -ne 7 ]; then usage "Wrong number of arguments"; exit 2; fi
for f in "$1" "$2" "$3" "$4"; do [ -r "$f" ] || { usage "Cannot read: $f"; exit 2; }; done
[ "$5" != "$6" ] || { usage "The two models must differ"; exit 2; }
[ -d "$7" ] && [ -w "$7" ] || { usage "cache_dir must be an existing writable directory: $7"; exit 2; }
{ echo "$BASENAME: reads:  $1, $2, $3, $4"; echo "$BASENAME: writes: $7/{CLAUDE.md,constitution.wm.jsonl,constitution.precedents.jsonl,llint_issue.json,llint_bin}$([ "$dry" = 0 ] || echo ' (dry-run: nothing is written)')"; } >&2
PYTHONPATH="$SCRIPT_DIR" exec python3 -B "$SCRIPT_DIR/llint_cache_issue.py" "$1" "$2" "$3" "$4" "$5" "$6" "$7" "$dry" "$SCRIPT_DIR"
