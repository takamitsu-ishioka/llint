# 通った推論(前提から導けるようになったもの)を見分ける小さな部品。llint_premise_open.sh から呼ばれる。
#   pass: 答え(stdin)と、もう 1 つの LLM の答え(file)の両方が「導ける」の推論の id を出す
#   split: 片方だけが「導ける」の推論を、問い直せる形(stdin の行のまま)で出す
#   mark: 通っていないが答えが割れた推論の id の一覧(file)にある候補に、split の印を付ける
#   drop: 通った推論の id の一覧(file)にある推論を、stdin から除いて出す
import json
import sys

path, mode = sys.argv[1], sys.argv[2]
rows = [(json.loads(l), l) for l in sys.stdin if l.strip()]
with open(path, encoding="utf-8") as f:
    if mode in ("pass", "split"):
        other = {r["id"]: r["answer"] == "導ける" for r in map(json.loads, filter(str.strip, f))}
        for r, l in rows:
            mine = r["answer"] == "導ける"
            if mode == "pass" and mine and other.get(r["id"]):
                print(r["id"])
            if mode == "split" and r["id"] in other and mine != other[r["id"]]:
                sys.stdout.write(l)
    elif mode == "mark":
        ids = {l.strip() for l in f}
        for r, _ in rows:
            if r["candidate"]["id"] in ids:
                r["candidate"]["split"] = True
            print(json.dumps(r, ensure_ascii=False))
    else:
        done = {l.strip() for l in f}
        for r, l in rows:
            if r.get("candidate", r)["id"] not in done:
                sys.stdout.write(l)
