# 「導ける」と答えた問い(stdin)から、使ったと答えた前提を 1 つずつ抜いた問いを作る。llint_derivation_ablate.sh から呼ばれる。
# 抜いても「導ける」なら、その前提は飾りだった。id は「元の id-抜いた前提」。
import json
import sys

n = 0
for line in sys.stdin:
    if not line.strip():
        continue
    r = json.loads(line)
    if r["answer"] != "導ける":
        continue
    for u in r["used"]:
        print(json.dumps({"id": f"{r['id']}-{u}", "of": r["id"], "removed": u,
                          "premises": [p for p in r["premises"] if p["id"] != u],
                          "x": None if u == "X" else r["x"], "y": r["y"]}, ensure_ascii=False))
        n += 1
print(f"llint_derivation_ablate: {n} question(s). Next: llint_derivation_ask.sh with the same model", file=sys.stderr)
