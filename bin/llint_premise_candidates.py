# 「足りない」と答えられた前提(stdin)ごとに、ヒトに見せる前のふるいの問いを 2 つ作る。llint_premise_candidates.sh から呼ばれる。
#   with : 元の前提に足すと導けるか。導けなければ見せない
#   alone: 元の前提を使わず、その前提と X だけで導けるか。導けるなら、推論の言い換えかもしれない
import json
import sys

per_model = int(sys.argv[1])
found = {}  # (推論, モデル) → 前提の文 → [出た回数, 答え]
for line in sys.stdin:
    if not line.strip():
        continue
    r = json.loads(line)
    if r["answer"] != "足りない":
        continue
    text = r["missing"].rstrip("。")
    if text in {a.rstrip("。") for a in r.get("avoid", [])}:
        continue
    found.setdefault((r.get("of", r["id"]), r["model"]), {}).setdefault(text, [0, r])[0] += 1
n = 0
for (i, model), texts in found.items():
    for k, (text, (_, r)) in enumerate(sorted(texts.items(), key=lambda t: -t[1][0])[:per_model], 1):
        n += 1
        cand = {"id": i, "premise": text + "。", "proposer": model, "premises": r["premises"], "source": r.get("source")}
        m = {"id": "M", "text": text}
        for test, ps in (("with", r["premises"] + [m]), ("alone", [m])):
            print(json.dumps({"id": f"{i}/{model}{k}/{test}", "test": test, "candidate": cand,
                              "premises": ps, "x": r["x"], "y": r["y"]}, ensure_ascii=False))
print(f"llint_premise_candidates: {n} candidate(s). Next: llint_derivation_ask.sh with a model other than the proposer", file=sys.stderr)
