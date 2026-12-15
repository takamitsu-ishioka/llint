# 同じ文書を、2 つの世界モデルで検査した結果(JSON)を比べる。llint_check_compare.sh から呼ばれる。
# 命題の id は形式ごとに違うので、id を命題の文に置き換えてから比べる。指摘と、命題ごとの一致先の両方を見る。
import json
import re
import sys

from llint_records import load_file


def normalized(result_path, wm_path):
    _, props, _ = load_file(wm_path)
    ids = sorted(props, key=len, reverse=True)
    pat = re.compile(r"(?<![\w:])(" + "|".join(map(re.escape, ids)) + r")(?!\w)")
    text = lambda s: pat.sub(lambda m: "<" + props[m.group(1)]["text"] + ">", s) if isinstance(s, str) else s
    with open(result_path, encoding="utf-8") as f:
        r = json.load(f)
    out = {}
    for i in r["issues"]:
        # 矛盾は向きを問わないので、組の並びの違いは数えない
        key = [i["issue"], i["doc"], text(i["wm"])]
        out["issue " + " | ".join(key)] = (i["score"], text(i["message"]))
    for d, m in r["matches"].items():
        out[f"match {d}"] = (text(m["wm"]), m["sim"], text(m["via"]))
    return out


a, b = normalized(sys.argv[1], sys.argv[2]), normalized(sys.argv[3], sys.argv[4])
diffs = 0
for k in sorted(set(a) | set(b)):
    if a.get(k) != b.get(k):
        diffs += 1
        print(f"{k}\n  old: {a.get(k)}\n  new: {b.get(k)}")
issues = sum(1 for k in a if k.startswith("issue "))
print(f"llint_check_compare: {issues} issue(s) and {len(a) - issues} match(es) compared, {diffs} difference(s)", file=sys.stderr)
sys.exit(1 if diffs else 0)
