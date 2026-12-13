#!/bin/bash
# 命題グラフをエクスプローラーの形で見せる GUI(Tk。WSLg で Windows の画面に窓を出す)。stdin から芯の (GRAPH ...) を 1 つ受けて描く。
# 左のペインに命題の木を縦に並べ、クリックしたノードの中身を右のペインに出す(命題なら語のまとまりの木を入れ子の矩形で)。
# ◆ は木の中の 2 か所以上に出るノード。窓を閉じたら終わる。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: llint_wm_serve.sh < commands.sexpr | $BASENAME"
    echo "example: printf '(LOAD (\"examples/software_install.wm\"))\n(SHOW)\n' | llint_wm_serve.sh | $BASENAME"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
}

if [ "$#" -ne 0 ]; then usage "Too many arguments"; exit 1; fi
if [ -t 0 ]; then usage "stdin is required"; exit 1; fi
if [ -z "${DISPLAY:-}" ]; then
  echo "$BASENAME: no DISPLAY; this needs WSLg (Windows 11) or another X server" >&2
  exit 1
fi

PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_wm_explore.py"
