# くり返した答え(stdin)を推論ごとに数える。llint_derivation_tally.sh から呼ばれる。
# 出力(JSON Lines): {"id", "x", "y", "yes", "answered", "total", "passed", "premises", "used", "missing", "source"}(controls なら expected も)
import json
import sys

total = int(sys.argv[1])
rows = {}
for line in sys.stdin:
    if not line.strip():
        continue
    a = json.loads(line)
    r = rows.setdefault(a["of"], {"id": a["of"], "x": a["x"], "y": a["y"], "yes": 0, "answered": 0, "total": total,
                                  "premises": [p["text"] for p in a["premises"]], "used": {}, "missing": [], "source": a.get("source"),
                                  **({"expected": a["expected"]} if "expected" in a else {})})
    r["answered"] += 1
    r["yes"] += a["answer"] == "導ける"
    text = {p["id"]: p["text"] for p in a["premises"]}
    for u in a.get("used") or []:
        if u in text:
            r["used"][text[u]] = r["used"].get(text[u], 0) + 1
    if a.get("missing") and a["missing"] not in r["missing"]:
        r["missing"].append(a["missing"])
for r in rows.values():
    if r["answered"] > total:
        print(f"llint_derivation_tally: {r['id']} has {r['answered']} answers, more than {total}", file=sys.stderr)
        print("Next: pass times x models as <total>.", file=sys.stderr)
        sys.exit(2)
    r["passed"] = r["yes"] == total
    print(json.dumps(r, ensure_ascii=False))
print(f"llint_derivation_tally: {sum(r['passed'] for r in rows.values())} of {len(rows)} inference(s) passed (all {total} answers must be 導ける)", file=sys.stderr)
