# llint_graph_render.sh の下請け。命題グラフ(stdin)を S 式の見え方にする。
# 形式: (GRAPH 根の関係 ... 孤立した命題 ...)
#   関係 = (SUPPORTS 前提 結論)(型名を大文字にしたシンボル)。結論が関係なら入れ子
#   命題 = (PROP ("d1") ("文") (CONF ("0.4")))。conf が 1 なら CONF は省く。2 回目以降は (PROP ("d1"))
#   関係を支える関係は (BACKED_BY (SUPPORTS 前提)) として、支えられる関係の中に入れ子で出す(結論は外側の関係なので省く)
import sys

from llint_records import RecordError, parse_lines
from llint_sexpr import leaf, node, pretty


def main():
    try:
        _, props, rels = parse_lines(sys.stdin, "stdin")
    except RecordError as ex:
        print(f"llint_graph_render: {ex}", file=sys.stderr)
        print("Next: fix the reported record, then rerun.", file=sys.stderr)
        sys.exit(2)
    by_id = {r["id"]: r for r in rels if r.get("id")}
    shown = set()

    def item(i):
        if i in by_id:
            return rel(by_id[i])
        if i in shown:
            return node("PROP", [leaf(i)])
        shown.add(i)
        p = props[i]
        kids = [leaf(i), leaf(p["text"])]
        if p["conf"] != 1.0:
            kids.append(node("CONF", [leaf(f"{p['conf']:g}")]))
        return node("PROP", kids)

    def rel(r, backer=False):
        # 支える関係(backer)の結論は、外側の関係そのものなので書かない
        kids = [item(r["from"])] + ([] if backer else [item(r["to"])])
        kids += [node("BACKED_BY", [rel(b, True)]) for b in rels if r.get("id") and b["to"] == r["id"]]
        return node(r["type"].upper(), kids)

    # 矢印を支える関係は、支えられる関係の中に BACKED_BY として入れ子で出す
    top = [rel(r) for r in rels if r["to"] not in by_id]
    top += [item(i) for i in props if i not in shown]
    print(pretty(node("GRAPH", top)))
    print(f"llint_graph_render: {len(props)} proposition(s), {len(rels)} relation(s)", file=sys.stderr)
    print("Next: read the structure; edit the JSON Lines (the source), not this view.", file=sys.stderr)


main()
