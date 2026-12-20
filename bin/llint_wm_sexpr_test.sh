#!/bin/bash
# llint_wm_sexpr.sh・llint_wm_same.sh・llint_check_compare.sh と、llint_prop_tree.py の検査の試験。LLM は使わない。引数なしで動かす。
# 終了コード: 0 = 全部 OK、1 = 失敗あり
set -uo pipefail
B="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; X="$B/../examples"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
bad=0
t() { if eval "$2" > "$W/out" 2>&1; then echo "ok   $1"; else echo "FAIL $1"; sed 's/^/     /' "$W/out" | head -5; bad=1; fi; }
py() { PYTHONPATH="$B" python3 "$B/llint_prop_tree.py" "$@"; }
cut1() { printf '1\t%s\n' "$1" > "$W/want"; printf '1\t%s\n' "$2" | py build "$W/want" "$W/failed"; }  # <文> <LLM の答え>
trees() { python3 -c 'import json,sys
for l in sys.stdin:
    r = json.loads(l)
    if r["kind"] == "prop": print(r["text"] + "\t" + r["tree"])'; }
for n in software_install consultation_wait; do
  printf '(LOAD ("%s"))\n(SHOW)\n' "$X/$n.wm" | "$B/llint_wm_serve.sh" 2>/dev/null | tail -n 1 | "$B/llint_wm_records.sh" > "$W/$n.wm.jsonl" 2>/dev/null
  trees < "$W/$n.wm.jsonl" > "$W/$n.tsv"
  "$B/llint_wm_sexpr.sh" "$W/$n.tsv" < "$X/$n.wm.jsonl" > "$W/$n.wm" 2>/dev/null
  t "$n: JSON Lines to S-expressions keeps the content" '"$B/llint_wm_same.sh" "$X/$n.wm.jsonl" "$W/$n.wm"'
  t "$n: the C++ core writes it back byte for byte" '"$B/llint_sexpr_canon.sh" < "$W/$n.wm" 2>/dev/null | cmp - "$W/$n.wm"'
done
n=software_install
sed '1s/("[^"]*")/("違う語")/' "$W/$n.tsv" > "$W/broken.tsv"
t "a tree that does not read back stops it" '"$B/llint_wm_sexpr.sh" "$W/broken.tsv" < "$X/$n.wm.jsonl"; [ $? = 2 ]'
t "a missing tree stops it" '"$B/llint_wm_sexpr.sh" /dev/null < "$X/$n.wm.jsonl"; [ $? = 2 ]'
sed '0,/"conf": 1.0/s//"conf": 0.5/' "$X/$n.wm.jsonl" > "$W/conf.wm.jsonl"
t "a changed degree is found" '! cmp -s "$W/conf.wm.jsonl" "$X/$n.wm.jsonl" && { "$B/llint_wm_same.sh" "$W/conf.wm.jsonl" "$X/$n.wm"; [ $? = 1 ]; }'
t "spaces come back as written" 'cut1 "AI は 2 通り作る" "((AI は) ((2 通り) 作る))" | grep -qF "(\"AI \")" && [ ! -s "$W/failed" ]'
t "a dropped word is refused" 'cut1 "迷ったら作る" "(迷っ たら)"; [ -s "$W/failed" ]'
t "a changed word is refused" 'cut1 "迷ったら作る" "(迷え ば) 作る"; [ -s "$W/failed" ]'
t "an added word is refused" 'cut1 "迷ったら作る" "(迷っ たら) 必ず 作る"; [ -s "$W/failed" ]'
t "a name cut in two is refused" 'cut1 "版は v2 だ" "(版 は) ((v 2) だ)"; [ -s "$W/failed" ]'
t "unbalanced brackets are repaired" 'cut1 "迷ったら作る" "((迷っ たら 作る" && [ ! -s "$W/failed" ]'
python3 - "$X/$n.wm.jsonl" > "$W/clash.wm.jsonl" <<'P'
import json, sys
recs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
new = {r["id"]: f"d{i}" for i, r in enumerate((r for r in recs if r["kind"] == "prop"), 1)}
for r in recs:
    if "id" in r: r["id"] = new.get(r["id"], r["id"])
    if "members" in r: r["members"] = [new.get(m, m) for m in r["members"]]
    print(json.dumps(r, ensure_ascii=False))
P
t "the same ids in the document and the model do not confuse the comparison" '"$B/llint_check_compare.sh" "$W/clash.wm.jsonl" "$X/$n.wm" 0.6 text < "$X/ffmpeg_doc.props.jsonl"'
[ "$bad" = 0 ] && echo "all ok" || echo "some failed"
exit "$bad"
