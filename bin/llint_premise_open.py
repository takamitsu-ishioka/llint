# 通った推論を stdin から除く。llint_premise_open.sh から呼ばれる。
import json
import sys

with open(sys.argv[1], encoding="utf-8") as f:
    done = {r["id"] for r in map(json.loads, filter(str.strip, f)) if r["passed"]}
for line in sys.stdin:
    if line.strip():
        r = json.loads(line)
        if r.get("candidate", r)["id"] not in done:
            sys.stdout.write(line)
