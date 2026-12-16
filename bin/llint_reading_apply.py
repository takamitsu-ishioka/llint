# ヒトが選んだ読み方(ログ)を命題グラフ(stdin)に当てはめる。llint_reading_apply.sh から呼ばれる。
import json
import sys

from llint_reading import apply, latest
from llint_records import RecordError, dump, parse_lines

try:
    with open(sys.argv[1], encoding="utf-8") as f:
        chosen = latest([json.loads(l) for l in f if l.strip()], sys.argv[2])
    meta, props, graphs = parse_lines(sys.stdin, "stdin")
    n = apply(props, graphs, chosen)
    lines = [json.dumps({"kind": "graph", **g}, ensure_ascii=False) for g in graphs.values()]
    parse_lines([json.dumps({"kind": "prop", **p}, ensure_ascii=False) for p in props.values()] + lines, "result")  # 壊れた形を下流へ渡さない
except (RecordError, OSError, json.JSONDecodeError) as ex:
    print(f"llint_reading_apply: {ex}\nNext: check the log and the input, then rerun.", file=sys.stderr)
    sys.exit(2)
dump(meta, props, graphs)
print(f"llint_reading_apply: {n} reading(s) applied. Next: llint_premise_review.sh", file=sys.stderr)
