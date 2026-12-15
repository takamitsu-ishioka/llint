# 芯の (GRAPH ...) を読み、GUI が描く木に展開する。GUI の部品から import する。
# 木の原則(ヒトの決定、2026-12-13): 天辺の中央に根。葉を左から右へ拾うと原文をおおむね復元できる。
# そのため、共有されたノード(同じ命題が 2 か所以上に現れる)も、現れる場所ごとに 1 つの出現として展開する。
from llint_sexpr import children, label, parse_one, surface


def read_graph(src):
    g = parse_one(src)
    if label(g) == "ERROR":
        raise SystemExit(f"llint_wm_graph: the core returned an error: {children(g)[0][0]}")
    if label(g) != "GRAPH":
        raise SystemExit(f"llint_wm_graph: expected (GRAPH ...), got ({label(g)} ...)")
    k = children(g)
    name, by, signed_by, roots, items = k[0][0], k[1][0], k[2][0], [r[0] for r in children(k[3])], k[4:]
    nodes = {}
    for it in items:
        kind, kids = label(it), children(it)
        h = kids[0][0]
        if kind == "PROP":
            nodes[h] = {"kind": "PROP", "degree": kids[1][0], "text": surface(kids[2]), "tree": kids[2], "kids": []}
        else:
            nodes[h] = {"kind": kind, "kids": [c[0] for c in kids[1:]]}
    return name, by, signed_by, roots, nodes


def expand(roots, nodes):
    """根から木を展開する。共有されたノードは出現ごとに別の出現(occurrence)になる。
    返り値: 出現のリスト [{"id", "handle", "depth", "kids"}]。0 番は根(DOC)。"""
    occ = [{"id": "o0", "handle": None, "depth": 0, "kids": []}]

    def walk(h, depth, path):
        if h in path:
            raise SystemExit(f"llint_wm_graph: cycle at {h}")
        o = {"id": f"o{len(occ)}", "handle": h, "depth": depth, "kids": []}
        occ.append(o)
        o["kids"] = [walk(c, depth + 1, path | {h}) for c in nodes[h]["kids"]]
        return o["id"]

    occ[0]["kids"] = [walk(r, 1, frozenset()) for r in roots]
    return occ
