# 文書の推論(supports)ごとに「.wm の前提の全部と X から Y が導けるか」という問いを作る。llint_derivation_questions.sh から呼ばれる。
# 出力(JSON Lines): {"id", "premises": [{"id", "text"}], "x", "y"}。doc の形式が controls なら expected も引き継ぐ。
import json
import sys

from llint_premises import load_premises, sentence
from llint_records import RecordError, parse_lines

wm_path, form = sys.argv[1], sys.argv[2]


try:
    premises = [{k: p[k] for k in ("id", "wm", "text")} for p in load_premises(wm_path)]
    out = []
    if form == "controls":
        for line in sys.stdin:
            if line.strip():
                r = json.loads(line)
                out.append({"id": r["id"], "premises": premises, "x": r["x"], "y": r["y"], "expected": r["expected"]})
    else:
        _, props, graphs = parse_lines(sys.stdin, "stdin")

        def show(i):
            if i in props:
                return sentence(props[i])
            g = graphs[i]
            parts = [show(m) for m in g["members"]]
            if g["type"] == "supports":
                return f"「{parts[0]}」ならば「{parts[1]}」"
            return (" かつ " if g["type"] == "and" else f" {g['type']} ").join(f"「{p}」" for p in parts)

        def source(i):
            """結論の命題がある段落。ヒトに見せるためのもので、LLM には渡さない。"""
            while i in graphs:
                i = graphs[i]["members"][-1]
            return props[i].get("source", {}).get("text")

        for g in graphs.values():
            if g["type"] == "supports":
                a, b = g["members"]
                out.append({"id": f"{a}->{b}", "premises": premises, "x": show(a), "y": show(b), "source": source(b)})
except (RecordError, OSError, KeyError, json.JSONDecodeError) as ex:
    print(f"llint_derivation_questions: {ex}", file=sys.stderr)
    print("Next: fix the input, then rerun.", file=sys.stderr)
    sys.exit(2)
for q in out:
    print(json.dumps(q, ensure_ascii=False))
print(f"llint_derivation_questions: {len(out)} question(s), {len(premises)} premise(s). Next: llint_derivation_ask.sh", file=sys.stderr)
