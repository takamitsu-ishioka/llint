# llint_review_status.sh から呼ぶ。説明はそちらに書く。
import json, sys
import llint_review_lib as lib

doc = json.load(sys.stdin)
st = lib.statuses(doc, lib.load_log(sys.argv[1]))
left = 0
for pid in doc["props"]:
    s, _, who = st[pid]
    print(f"{pid}\t{s}\t{who or ''}")
    left += s != "ok"
if left:
    print(f"llint_review_status: {left} of {len(st)} not accepted yet. Next: run llint_review.sh", file=sys.stderr)
    sys.exit(1)
print(f"llint_review_status: all {len(st)} accepted", file=sys.stderr)
