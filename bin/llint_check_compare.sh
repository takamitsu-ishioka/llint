#!/bin/bash
# 同じ世界モデルの 2 つの形式(JSON Lines と S 式)で同じ文書(stdin)を検査し、食い違いだけを stdout に出す(大前提3 DJC)。
# 検査器を直したとき・C++ に移したときに、結果が変わっていないかを見るのにも使う。
# exit code: 0 = 一致、1 = 食い違いあり、2 = 入力・引数の誤り。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$#" -ne 4 ] || [ -t 0 ]; then
  {
    if [ "$#" -ne 4 ]; then echo "$BASENAME: Wrong number of arguments"; else echo "$BASENAME: stdin is required"; fi
    echo "usage: $BASENAME <world_model.wm.jsonl> <world_model.wm> <threshold 0..1> <text|tree|embed> < document_propositions.jsonl"
    echo "example: $BASENAME examples/software_install.wm.jsonl examples/software_install.wm 0.6 embed < examples/ffmpeg_doc.props.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/doc.jsonl"
path="${2//\\/\\\\}"; path="${path//\"/\\\"}"
printf '(LOAD ("%s"))\n(SHOW)\n' "$path" | "$SCRIPT_DIR/llint_wm_serve.sh" | tail -n 1 \
  | "$SCRIPT_DIR/llint_wm_records.sh" > "$tmp/new.wm.jsonl" || exit 2
check() {  # 指摘ありの 1 は正常。2 以上だけを誤りとする
  local rc=0
  "$SCRIPT_DIR/llint_document_check.sh" "$1" "$2" "$3" json < "$tmp/doc.jsonl" > "$4" 2> "$tmp/err" || rc=$?
  if [ "$rc" -ge 2 ]; then cat "$tmp/err" >&2; exit 2; fi
}
# 文書の命題と世界モデルの命題が同じ id(d1 など)を持つと、指摘の文の中で見分けられない。世界モデルの側に印を付けてから検査する
python3 -c '
import json, sys
for l in sys.stdin:
    if l.strip():
        r = json.loads(l)
        if "id" in r: r["id"] = "old:" + r["id"]
        if "members" in r: r["members"] = ["old:" + m for m in r["members"]]
        print(json.dumps(r, ensure_ascii=False))' < "$1" > "$tmp/old.wm.jsonl"
check "$tmp/old.wm.jsonl" "$3" "$4" "$tmp/old.json"
check "$tmp/new.wm.jsonl" "$3" "$4" "$tmp/new.json"
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_check_compare.py" "$tmp/old.json" "$tmp/old.wm.jsonl" "$tmp/new.json" "$tmp/new.wm.jsonl"
