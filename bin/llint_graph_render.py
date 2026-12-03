# llint_graph_render.sh の下請け。命題グラフ(stdin)を S 式の見え方にする。
# 表(JSON Lines)と同じ木の形をそのまま書く。根の命題グラフから再帰的に下りる:
#   命題グラフ = (型を大文字にしたシンボル ("id") 子 ...)   例: (SUPPORTS ("g1") 前提 結論)、(AND ("g2") A B)、(DOC 子 ...)
#   命題      = (PROP ("d1") ("文") (CONF ("0.4")))       conf が 1 なら CONF は省く
#   同じノードが 2 回目以降に現れたら、id だけを書く: (PROP ("d1"))、(SUPPORTS ("g1"))(有向非巡回グラフなので共有がある)
import sys

from llint_records import RecordError, parse_lines, root
from llint_sexpr import leaf, node, pretty


def main():
    try:
        _, props, graphs = parse_lines(sys.stdin, "stdin")
    except RecordError as ex:
        print(f"llint_graph_render: {ex}", file=sys.stderr)
        print("Next: fix the reported record, then rerun.", file=sys.stderr)
        sys.exit(2)
    shown = set()

    def render(i):
        if i in shown:
            return node("PROP" if i in props else graphs[i]["type"].upper(), [leaf(i)])
        shown.add(i)
        if i in props:
            p = props[i]
            kids = [leaf(i), leaf(p["text"])]
            if p["conf"] != 1.0:
                kids.append(node("CONF", [leaf(f"{p['conf']:g}")]))
            return node("PROP", kids)
        return graph(graphs[i])

    def graph(g):
        return node(g["type"].upper(), ([leaf(g["id"])] if g["id"] else []) + [render(m) for m in g["members"]])

    print(pretty(graph(root(props, graphs))))
    print(f"llint_graph_render: {len(props)} proposition(s), {len(graphs)} graph(s)", file=sys.stderr)
    print("Next: read the structure; edit the JSON Lines (the source), not this view.", file=sys.stderr)


main()
