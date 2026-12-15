# 「足りない」と答えられた前提(stdin)ごとに、ヒトに見せる前のふるいの問いを 2 つ作る。llint_premise_candidates.sh から呼ばれる。
#   with : 元の前提に足すと導けるか。導けなければ見せない
#   alone: 元の前提を使わず、その前提と X だけで導けるか。導けるなら、推論の言い換えかもしれない
import json
import sys

n = 0
for line in sys.stdin:
    if not line.strip():
        continue
    r = json.loads(line)
    if r["answer"] != "足りない":
        continue
    n += 1
    cand = {"id": r["id"], "premise": r["missing"], "proposer": r["model"], "premises": r["premises"]}
    m = {"id": "M", "text": r["missing"]}
    for test, ps in (("with", r["premises"] + [m]), ("alone", [m])):
        print(json.dumps({"id": f"{r['id']}/{r['model']}/{test}", "test": test, "candidate": cand,
                          "premises": ps, "x": r["x"], "y": r["y"]}, ensure_ascii=False))
print(f"llint_premise_candidates: {n} candidate(s). Next: llint_derivation_ask.sh with a model other than the proposer", file=sys.stderr)
