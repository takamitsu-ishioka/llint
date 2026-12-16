# 前に同じ問いへ答えがあればそれを使い、無い問いだけを LLM に聞く。llint_derivation_ask_cached.sh から呼ばれる。
# 同じ問い = モデル・LLM への指示(llint_derivation_ask.py の中身)・前提・x・y・退けた案・理由・くり返しの何回目か、が全部同じもの。
import hashlib
import json
import os
import subprocess
import sys

cache_path, model, parallel = sys.argv[1:4]
BIN = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(BIN, "llint_derivation_ask.py"), encoding="utf-8") as f:
    version = hashlib.sha256(f.read().encode()).hexdigest()


def key(q):
    nth = q["id"].rsplit("#", 1)[1] if "of" in q else ""
    body = [version, model, [[p["id"], p["text"]] for p in q["premises"]], q["x"], q["y"], q.get("avoid"), q.get("reasons"), nth]
    return hashlib.sha256(json.dumps(body, ensure_ascii=False).encode()).hexdigest()


known = {}
if os.path.exists(cache_path):
    with open(cache_path, encoding="utf-8") as f:
        known = {r["key"]: r["value"] for r in map(json.loads, filter(str.strip, f))}
questions = [json.loads(l) for l in sys.stdin if l.strip()]
new = [q for q in questions if key(q) not in known]
print(f"llint_derivation_ask_cached: {len(questions) - len(new)}/{len(questions)} already answered by {model}", file=sys.stderr)
rc = 0
if new:
    # 途中で止められても、答えが出た分は残るように、1 行ずつ受け取って書く
    p = subprocess.Popen([os.path.join(BIN, "llint_derivation_ask.sh"), model, parallel], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    p.stdin.write("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in new))
    p.stdin.close()
    by_id = {q["id"]: key(q) for q in new}
    with open(cache_path, "a", encoding="utf-8") as f:
        for line in p.stdout:
            a = json.loads(line)
            known[by_id[a["id"]]] = v = {k: a[k] for k in ("answer", "used", "missing")}
            f.write(json.dumps({"key": by_id[a["id"]], "value": v}, ensure_ascii=False) + "\n")
            f.flush()
    rc = p.wait()
for q in questions:
    if key(q) in known:
        print(json.dumps({**q, "model": model, **known[key(q)]}, ensure_ascii=False))
sys.exit(rc)
