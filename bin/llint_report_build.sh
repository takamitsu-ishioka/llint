#!/bin/bash
# 検査の結果を、1 枚の静的なページ(HTML)にして stdout に出す。決定的(LLM は使わない)。
# 通った推論・崩れた推論・まだ決まっていない推論と、ヒトが答えた事実を載せる。ヒトの答えが入るので、出力は git に入れない。
# <history.jsonl> は llint_premise_review.sh が作業ディレクトリに残す、問い直しごとの集計。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -ne 4 ] || [ ! -f "$2" ] || [ ! -f "$4" ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or file not found"
    echo "usage: $BASENAME <name> <log.jsonl> <signer> <history.jsonl> > report.html"
    echo "example: $BASENAME paper_benefits _premise_log.jsonl kisaburo_y _review/paper_benefits/history.jsonl > _review/paper_benefits/report.html"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_report_build.py" "$@"
