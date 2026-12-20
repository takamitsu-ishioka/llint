# llint_wm_sexpr.sh から呼ばれる。llint_wm_records.py の逆向き。
#   supports [A, B] → (IF A B)    requires [A, B] → (IF (NOT B) (NOT A))
#   contradicts [A, B] → (IF A (NOT B))    and [A, B, ...] → (AND A B ...)
import json
import sys

from llint_sexpr import SexprError, leaf, node, parse_one, pretty, surface


def die(msg, nxt):
    print(f"llint_wm_sexpr: {msg}\nNext: {nxt}", file=sys.stderr)
    sys.exit(2)


def main():
    trees = {}
    with open(sys.argv[1], encoding="utf-8") as f:
        for line in f:
            if line.strip():
                text, _, tree = line.rstrip("\n").partition("\t")
                trees[text] = tree
    recs = [json.loads(l) for l in sys.stdin if l.strip()]
    metas = [r for r in recs if r["kind"] == "meta"]
    if len(metas) != 1:
        die("expected exactly one meta record", "check the JSON Lines world model")
    meta, built, graphs, missing = metas[0], {}, {}, []
    for r in recs:
        if r["kind"] == "graph":
            graphs[r["id"]] = r
        elif r["kind"] == "prop":
            if r["text"] not in trees:
                missing.append(r["text"])
                continue
            try:
                tree = parse_one(trees[r["text"]])
            except SexprError as e:
                die(f"bad tree for {r['text']!r}: {e}", "remove that row and make it again")
            if surface(tree) != r["text"]:
                die(f"the tree does not read back as the sentence: {r['text']}", "remove that row and make it again")
            built[r["id"]] = node("PROP", [node("ASSERT", [leaf(f"{r['conf']:g}")]), tree])
    if missing:
        die(f"no tree for {len(missing)} sentence(s): {missing[0]}", "make them with llint_prop_tree.sh")
    neg = lambda t: node("NOT", [t])

    def make(i, path=()):
        if i in built:
            return built[i]
        if i not in graphs or i in path:
            die(f"unknown id or cycle: {i}", "check the JSON Lines world model")
        g = graphs[i]
        k = [make(m, path + (i,)) for m in g["members"]]
        forms = {"supports": lambda: node("IF", k), "and": lambda: node("AND", k),
                 "requires": lambda: node("IF", [neg(k[1]), neg(k[0])]),
                 "contradicts": lambda: node("IF", [k[0], neg(k[1])])}
        if g["type"] not in forms:
            die(f"the relation type {g['type']} has no S-expression form", "leave it in JSON Lines")
        built[i] = forms[g["type"]]()
        return built[i]

    used = {m for g in graphs.values() for m in g["members"]}
    roots = [make(r["id"]) for r in recs if r["kind"] in ("prop", "graph") and r["id"] not in used]
    print(pretty(node("WM", [leaf(meta["name"]), leaf(meta.get("proposed_by") or ""), leaf(meta.get("signed_by") or ""), node("DOC", roots)])))
    print(f"llint_wm_sexpr: {meta['name']}: {len(built) - len(graphs)} propositions, {len(graphs)} relations, {len(roots)} roots", file=sys.stderr)
    print("Next: check it with llint_wm_same.sh", file=sys.stderr)


main()
