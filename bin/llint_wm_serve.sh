#!/bin/bash
# LLint の芯(試作)。命令を 1 行 1 つの S 式で stdin から受け、答えを 1 行 1 つの S 式で stdout に返す。
# GUI・CLI・AI が同じ入口を使う。誤りは (ERROR ("...")) を返して続ける。stdin が閉じたら終わる。
# 命令: (LOAD ("path"))  .wm を読む → (OK ("名前") ("根の数"))
#       (SHOW)           全体をハンドル付きで返す → (GRAPH ("名前") ("提案者") ("署名者") (ROOTS ("n1") ...) (PROP ("n1") ("度合い") 木) (IF ("n3") ("n1") ("n2")) ...)
# ハンドル(n1 など)はこのプロセスの間だけ有効で、ファイルには書かない。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$#" -ne 0 ]; then
  {
    echo "$BASENAME: Too many arguments"
    echo "usage: $BASENAME < commands.sexpr"
    echo "example: printf '(LOAD (\"examples/software_install.wm\"))\n(SHOW)\n' | $BASENAME"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 1
fi

PYTHONPATH="$SCRIPT_DIR" exec python3 "$SCRIPT_DIR/llint_wm_serve.py"
