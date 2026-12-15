# 通った推論(前提から導けるようになったもの)を見分ける小さな部品。llint_premise_open.sh から呼ばれる。
#   pass: 答え(stdin)と、もう 1 つの LLM の答え(file)の両方が「導ける」の推論の id を出す
#   drop: 通った推論の id の一覧(file)にある推論を、stdin から除いて出す
import json
import sys

path, mode = sys.argv[1], sys.argv[2]
rows = [(json.loads(l), l) for l in sys.stdin if l.strip()]
with open(path, encoding="utf-8") as f:
    if mode == "pass":
        other = {r["id"] for r in map(json.loads, filter(str.strip, f)) if r["answer"] == "導ける"}
        for r, _ in rows:
            if r["answer"] == "導ける" and r["id"] in other:
                print(r["id"])
    else:
        done = {l.strip() for l in f}
        for r, l in rows:
            if r.get("candidate", r)["id"] not in done:
                sys.stdout.write(l)
