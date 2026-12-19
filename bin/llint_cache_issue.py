# llint_cache_issue.sh から呼ぶ。説明はそちらに書く。
import datetime, json, os, re, sys
import llint_cache_lib as cache
import llint_review_lib as review

md, wm, acc, prec, model_a, model_b, dest, dry, bin_dir = sys.argv[1:]
try:
    with open(md, encoding="utf-8") as f: text = f.read()
    with open(wm, encoding="utf-8") as f: rows = [json.loads(l) for l in f if l.strip()]
    log = review.load_log(acc)
    with open(prec, encoding="utf-8") as f: precedents = [json.loads(l) for l in f if l.strip()]
    if any(p["verdict"] not in ("breaks", "fine") or not (p["reading"] and p["rule"] and p["signer"]) for p in precedents):
        raise ValueError(f"a precedent needs a rule, a signer, a reading, and breaks or fine: {prec}")
except (OSError, ValueError, KeyError, TypeError) as ex:
    print(f"llint_cache_issue: {ex}. Next: fix the input and rerun", file=sys.stderr)
    sys.exit(2)
meta = next((r for r in rows if r.get("kind") == "meta"), {})
props = {r["id"]: {"text": r["text"]} for r in rows if r.get("kind") == "prop" and r["id"] != "goal"}   # goal は「目的に適う」。規則を矢印にするための目印
bad = [] if meta.get("signed_by") else ["the .wm has no signer"]
bad += [f"{i} ({s}): {props[i]['text']}" for i, (s, _, _) in review.statuses({"props": props}, log).items() if s != "ok"]
# 同じ命題の最後の答えだけが生きている。それと同じ文だけを「認められた文」とする
alive = {}
for r in log:
    if r.get("answer") == "ok": alive[r["id"]] = r["text"]
    elif r.get("answer") == "fix" and r.get("new_text"): alive[r["id"]] = r["new_text"]
bare = lambda t: re.sub(r"（判例: [^（）]*）$", "", t.strip().removesuffix("。")).removesuffix("。")
ok = {bare(t) for t in alive.values()}
body = re.sub(r"<!--.*?-->", "", text, flags=re.S).splitlines()
items = [bare(l[2:]) for l in body if l.startswith("- ")]
bad += [f"not accepted, but in {os.path.basename(md)}: {t}" for t in items if t not in ok]
bad += [f"{i} is missing from {os.path.basename(md)}: {p['text']}" for i, p in props.items() if bare(p["text"]) not in set(items)]
other = [l for l in body if l.strip() and not l.startswith("- ")]
print(f"llint_cache_issue: {len(props)} propositions, {len(items)} items in the text; {len(other)} other lines (headings, examples) carry no signature", file=sys.stderr)
for l in other: print(f"  unsigned: {l.strip()}", file=sys.stderr)   # ヒトが目で見る
current = {p["text"] for p in props.values()}
stale = [p for p in precedents if p["rule"] not in current]
precedents = [p for p in precedents if p["rule"] in current]
print(f"llint_cache_issue: {len(precedents)} precedents; {len(stale)} left out because their row is no longer in the constitution", file=sys.stderr)
for p in stale: print(f"  left out: {p['rule']} <- {p['reading']}", file=sys.stderr)
if bad or not props:
    for b in bad or ["no proposition in the .wm"]: print(f"  {b}", file=sys.stderr)
    print("llint_cache_issue: not issued. Next: have a human accept the rows above (llint_review.sh), then rebuild and rerun", file=sys.stderr)
    sys.exit(1)
if dry == "1":
    print("llint_cache_issue: OK (dry-run). Next: rerun without --dry-run", file=sys.stderr)
    sys.exit(0)


def put(name, data):   # 途中で止まっても半端なファイルを残さない
    tmp = os.path.join(dest, f".{name}.new")
    with open(tmp, "wb") as f: f.write(data)
    os.replace(tmp, os.path.join(dest, name))


put(cache.TEXT, text.encode("utf-8"))
with open(wm, "rb") as f: put(cache.WM, f.read())
put(cache.PRECEDENTS, "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in precedents).encode("utf-8"))
link = os.path.join(dest, cache.BIN)
if os.path.islink(link): os.unlink(link)
os.symlink(bin_dir, link)   # 通常のファイルやフォルダーがあれば、ここで止まる
put(cache.STAMP, (json.dumps({"issued_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "name": meta.get("name"), "signed_by": meta["signed_by"],
    "models": [model_a, model_b], "sha256": {n: cache.digest(os.path.join(dest, n)) for n in (cache.TEXT, cache.WM, cache.PRECEDENTS)}}, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
print(f"llint_cache_issue: issued. Next: use {dest} as the persona_dir of ghost_ask.sh", file=sys.stderr)
