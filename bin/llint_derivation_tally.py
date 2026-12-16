# くり返した答え(stdin)を推論ごとに数える。llint_derivation_tally.sh から呼ばれる。
# 出力(JSON Lines): {"id", "x", "y", "yes", "answered", "total", "passed"}(controls なら expected も)
import json
import sys

total = int(sys.argv[1])
rows = {}
for line in sys.stdin:
    if not line.strip():
        continue
    a = json.loads(line)
    r = rows.setdefault(a["of"], {"id": a["of"], "x": a["x"], "y": a["y"], "yes": 0, "answered": 0, "total": total,
                                  **({"expected": a["expected"]} if "expected" in a else {})})
    r["answered"] += 1
    r["yes"] += a["answer"] == "導ける"
for r in rows.values():
    if r["answered"] > total:
        print(f"llint_derivation_tally: {r['id']} has {r['answered']} answers, more than {total}", file=sys.stderr)
        print("Next: pass times x models as <total>.", file=sys.stderr)
        sys.exit(2)
    r["passed"] = r["yes"] == total
    print(json.dumps(r, ensure_ascii=False))
print(f"llint_derivation_tally: {sum(r['passed'] for r in rows.values())} of {len(rows)} inference(s) passed (all {total} answers must be 導ける)", file=sys.stderr)
