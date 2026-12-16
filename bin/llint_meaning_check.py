# 集計した答えを、指摘の一覧にする。llint_meaning_check.sh から呼ばれる。LLM は使わない。
import json
import sys

q_path, tally_path, contradictions_path, form, incomplete = sys.argv[1:6]


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


tally = {r["id"]: r for r in rows(tally_path)}
issues, unchecked = [], []
for q in rows(q_path):
    r = tally.get(q["id"])
    if r is None or (r["answered"] < r["total"] and r["yes"] == r["answered"]):
        unchecked.append(q["id"])  # 答えが欠けただけで、導けないとは言われていない
    elif not r["passed"]:
        need = f"。足りない前提の例: {r['missing'][0]}" if r["missing"] else ""
        issues.append({"issue": "leap", "doc": q["id"], "other": "", "score": round(1 - r["yes"] / r["answered"], 2),
                       "message": f"「{q['x']}」→「{q['y']}」: 「導ける」は {r['answered']} 回中 {r['yes']} 回{need}", "missing": r["missing"]})
weak = 0
for c in rows(contradictions_path):
    if c["hits"] * 2 < c["total"]:  # 答えの半分に満たない組は誤報が多いので、数だけ知らせる
        weak += 1
        continue
    issues.append({"issue": "contradiction", "doc": c["a"], "other": c["b"], "score": round(c["hits"] / c["total"], 2),
                   "message": f"「{c['a_text']}」と「{c['b_text']}」は、同時には成り立たない（{c['total']} 回中 {c['hits']} 回）", "missing": []})
issues.sort(key=lambda i: -i["score"])
passed = [i for i, r in tally.items() if r["passed"]]
if form == "json":
    print(json.dumps({"issues": issues, "passed": passed, "unchecked": unchecked}, ensure_ascii=False, indent=2))
else:
    print("issue\tdoc\tother\tscore\tmessage")
    for i in issues:
        print(*(i[k] for k in ("issue", "doc", "other", "score", "message")), sep="\t")
print(f"llint_meaning_check: {len(passed)} inference(s) passed, {len(issues)} issue(s), {len(unchecked)} not checked", file=sys.stderr)
if weak:
    print(f"llint_meaning_check: {weak} weak contradiction(s) not listed. See {contradictions_path}", file=sys.stderr)
if unchecked or incomplete == "1":
    print("Next: some answers are missing. Check claude CLI auth/network/usage limit and rerun (the answers so far are reused).", file=sys.stderr)
    sys.exit(2)
print("Next: " + ("fix the document, or answer the questions of llint_premise_review.sh to add premises." if issues else "nothing to fix."), file=sys.stderr)
sys.exit(1 if issues else 0)
