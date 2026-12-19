#!/bin/bash
# LLint が発行した写し(llint_cache_issue.sh)が、発行したときのままかを確かめる。写しを読む主体が、読む直前に呼ぶ。LLM は使わない。
# 確かめるのは書き換えの有無だけ。正本が新しくなったかは見ない(読む主体から正本が見えるとは限らない)。
# exit code: 0 = 発行したまま、1 = 違う・印が無い、2 = 引数の誤り。
set -euo pipefail
BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
if [ "$#" -ne 1 ]; then
  { echo "$BASENAME: Wrong number of arguments"
    echo "usage: $BASENAME <cache_dir>"
    echo "example: $BASENAME ~/.ghost_constitution"
    echo; awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"; } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 -B -c '
import sys, llint_cache_lib as cache
try: s = cache.load_stamp(sys.argv[1])
except (OSError, ValueError, KeyError) as ex:
    print(f"llint_cache_check: {ex}. Next: issue it again with llint_cache_issue.sh", file=sys.stderr); sys.exit(1)
print("llint_cache_check: OK,", s["name"], "signed by", s["signed_by"] + ", issued", s["issued_at"], file=sys.stderr)' "$1"
