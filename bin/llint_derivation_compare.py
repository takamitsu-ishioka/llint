# 2 つの LLM の答えを突き合わせ、採用できるものとヒトに返すものに分ける。llint_derivation_compare.sh から呼ばれる。LLM は使わない。
# 裏付け: 使ったと答えた前提のうち、抜くと「導ける」でなくなるもの(必要な前提)が 1 つ以上ある。
# 判定: yes = 両方が導けると答え、両方に裏付けがある。no = 両方が導けるとは答えない。split = それ以外(ヒトに返す)。
import json
import sys


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def side(answers, ablated):
    rest = {(r["of"], r["removed"]): r["answer"] for r in load(ablated)}
    out = {}
    for r in load(answers):
        need = [u for u in r["used"] if rest.get((r["id"], u), "導ける") != "導ける"]
        out[r["id"]] = {**r, "need": need, "ok": r["answer"] == "導ける" and bool(need)}
    return out


def brief(r):
    if r["answer"] == "導ける":
        decor = [u for u in r["used"] if u not in r["need"]]
        return "導ける[" + ",".join(r["need"]) + "]" + (f" 飾り[{','.join(decor)}]" if decor else "")
    return r["answer"] + (f": {r['missing']}" if r["missing"] else "")


a, b = side(sys.argv[1], sys.argv[2]), side(sys.argv[3], sys.argv[4])
print("id\tverdict\texpected\tx\ty\ta\tb")
count = {"yes": 0, "no": 0, "split": 0}
wrong = 0
for i in a:
    if i not in b:
        print(f"llint_derivation_compare: {i} is missing in the second file", file=sys.stderr)
        sys.exit(2)
    p, q = a[i], b[i]
    v = "yes" if p["ok"] and q["ok"] else "no" if p["answer"] != "導ける" and q["answer"] != "導ける" else "split"
    count[v] += 1
    exp = p.get("expected", "")
    wrong += bool(exp) and v != exp
    print(i, v, exp, p["x"], p["y"], brief(p), brief(q), sep="\t")
print(f"llint_derivation_compare: {count}" + (f", {wrong} control(s) not as expected" if any('expected' in r for r in a.values()) else ""), file=sys.stderr)
print("Next: a human decides the split ones.", file=sys.stderr)
