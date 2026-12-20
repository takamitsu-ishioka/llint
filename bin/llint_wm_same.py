# llint_wm_same.sh から呼ばれる。id を使わず、文と関係の形だけで比べる。
import collections
import json
import sys


def contents(path):
    with open(path, encoding="utf-8") as f:
        recs = [json.loads(l) for l in f if l.strip()]
    by = {r["id"]: r for r in recs if r["kind"] != "meta"}

    def key(i):
        r = by[i]
        if r["kind"] == "prop":
            return f"「{r['text']}」[{float(r['conf']):g}]"
        return f"({r['type']} " + " ".join(key(m) for m in r["members"]) + ")"

    out = collections.Counter(key(i) for i in by)
    for m in (r for r in recs if r["kind"] == "meta"):
        out[f"meta name={m['name']} proposed_by={m.get('proposed_by')} signed_by={m.get('signed_by')}"] += 1
    return out


a, b = contents(sys.argv[1]), contents(sys.argv[2])
for mark, d in (("<", a - b), (">", b - a)):
    for k in sorted(d.elements()):
        print(f"{mark} {k}")
same = a == b
print(f"llint_wm_same: {'same' if same else 'DIFFERENT'} ({sum(a.values())} and {sum(b.values())} records)", file=sys.stderr)
print("Next: " + ("nothing to do" if same else "read the lines above (< first file, > second file)"), file=sys.stderr)
sys.exit(0 if same else 1)
