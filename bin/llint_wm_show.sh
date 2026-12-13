#!/bin/bash
# .wm を芯(llint_wm_serve.sh)で読み、見るだけの GUI(llint_wm_explore.sh)で開く。2 つの部品をパイプでつなぐだけの手順。
# 窓を閉じたら終わる。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$#" -ne 1 ]; then
  {
    if [ "$#" -lt 1 ]; then echo "$BASENAME: Too few arguments"; else echo "$BASENAME: Too many arguments"; fi
    echo "usage: $BASENAME <wm_file>"
    echo "example: $BASENAME examples/software_install.wm"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 1
fi
if [ ! -f "$1" ]; then
  echo "$BASENAME: $1 not found" >&2
  echo "Next: give a .wm file in S-expression form, e.g. examples/software_install.wm" >&2
  exit 1
fi

path="${1//\\/\\\\}"; path="${path//\"/\\\"}"
printf '(LOAD ("%s"))\n(SHOW)\n' "$path" | "$SCRIPT_DIR/llint_wm_serve.sh" | tail -n 1 | "$SCRIPT_DIR/llint_wm_explore.sh"
