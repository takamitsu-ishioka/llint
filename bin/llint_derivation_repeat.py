# 同じ問い(stdin)を <times> 回ずつに増やす。llint_derivation_repeat.sh から呼ばれる。
import json
import sys

times = int(sys.argv[1])
for line in sys.stdin:
    if line.strip():
        q = json.loads(line)
        for n in range(1, times + 1):
            print(json.dumps({**q, "id": f"{q['id']}#{n}", "of": q["id"]}, ensure_ascii=False))
