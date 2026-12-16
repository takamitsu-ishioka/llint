# 文書の中と、文書と世界モデルの間の矛盾を探す。llint_contradiction_find.sh から呼ばれる。
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from llint_premises import load_premises, sentence
from llint_records import RecordError, parse_lines

wm_paths, model_a, model_b, parallel, times = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "llint_premise_conflict.sh")
try:
    # 「A と B は同時には成り立たない」という矢印は、文書の 1 文と食い違いようがないので比べない
    known = [(p["wm"], p["text"]) for p in load_premises(wm_paths) if p["type"] != "contradicts"]
    _, props, graphs = parse_lines(sys.stdin, "stdin")
except (RecordError, OSError) as ex:
    print(f"llint_contradiction_find: {ex}", file=sys.stderr)
    print("Next: fix the reported record, then rerun.", file=sys.stderr)
    sys.exit(2)


def supposed(i):
    """仮定か。and は 1 つでも仮定なら仮定。矢印(X ならば Y)そのものは主張。"""
    if i in props:
        return props[i]["conf"] < 0.5 or i in conditional
    return graphs[i]["type"] == "and" and any(supposed(m) for m in graphs[i]["members"])


# 仮定から導いた結論(「検査さえ終わっていれば、どこにいてもよい」の後半)も、無条件の主張ではない。増えなくなるまで広げる
conditional = set()
while True:
    more = {g["members"][1] for g in graphs.values() if g["type"] == "supports" and g["members"][1] in props and supposed(g["members"][0])} - conditional
    if not more:
        break
    conditional |= more
jobs = []
for i, p in props.items():
    if not supposed(i):
        if known:
            jobs += [(i, sentence(p), list(known), m) for m in [model_a, model_b] * times]
        known.append((i, sentence(p)))  # 組は 1 度だけ調べる(前の命題とだけ比べる)


def ask(job):
    i, text, others, model = job
    p = subprocess.run([TOOL, model], input=json.dumps({"new": text, "known": [t for _, t in others]}, ensure_ascii=False) + "\n", capture_output=True, text=True)
    if p.returncode or not p.stdout.strip():
        return None
    found = set(json.loads(p.stdout)["conflicts"])
    return [(i, o) for o, t in others if t in found]


total = len([model_a, model_b]) * times
with ThreadPoolExecutor(parallel) as ex:
    answers = list(ex.map(ask, jobs))
hits = {}
for pairs in answers:
    for k in pairs or []:
        hits[k] = hits.get(k, 0) + 1
texts = dict(known)
for (a, b), n in sorted(hits.items(), key=lambda x: -x[1]):
    print(json.dumps({"a": a, "b": b, "a_text": texts[a], "b_text": texts[b], "hits": n, "total": total}, ensure_ascii=False))
failed = answers.count(None)
print(f"llint_contradiction_find: {len(jobs)} question(s), {failed} without a valid answer, {len(hits)} pair(s) found", file=sys.stderr)
if failed:
    print("Next: check claude CLI auth/network/usage limit and rerun. Pairs may be missing.", file=sys.stderr)
sys.exit(1 if failed else 0)
