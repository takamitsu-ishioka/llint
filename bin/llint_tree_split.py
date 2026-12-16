# 文書の節構造(S 式, stdin)を命題と命題グラフ(JSON Lines)に分ける。llint_tree_split.sh から呼ばれる。LLM は使わない。
# 入力の文法(終端ノード・非終端ノードの形は llint_sexpr.py):
#   (DOC CLAUSE ...)
#   CLAUSE = (CLAUSE ASSERT? PHRASE SUB ...)  PHRASE はその節自身の木、SUB は従属節
#   ASSERT = (ASSERT ("0.9"))               主張の度合い(0〜1)。命題の conf になる。省略すると 1.0
#   SUB    = (SUB ("接続表現") NODE SUB ...)  NODE は CLAUSE か AND。例: (SUB ("れば") (CLAUSE (PHRASE ...)))
#            SUB の中の SUB は、矢印(従属節 → 主節)そのものを支える節(命題グラフの再帰構造)
#   AND    = (AND ITEM ITEM ...)            すべてそろって 1 つの前提になる節のまとまり(「A て B れば C」の A と B)
#   ITEM   = (ITEM ("接続表現")? CLAUSE)     まとまりの 1 つの節。接続表現(て・し 等)は and そのものなので関係を張らない
# 変換の規則(決定的):
#   1. 節 1 つ = 命題 1 つ。text は PHRASE の表層、tree は PHRASE の S 式(1 行)。id は文書に現れる順(従属節が先)に d1, d2, ...
#   2. AND = 型 and の命題グラフ 1 つ(子は節の命題)。命題グラフの id は作った順に g1, g2, ...
#   3. 従属節(または AND)→ 主節 の向きに、接続表現の型(connectives.tsv)の命題グラフ [前提, 結論] を作る
#   3'. 矢印を支える節 → その矢印(命題グラフの id)。接続表現が無い(-)ときは supports
#   4. 表に無い接続表現は命題グラフを作らず、stderr に警告する(表に足すのは人間の精錬)
#   5. 最後に文書全体を型 doc の命題グラフ g0 にする。子は、どのグラフの子にもならなかったノード(現れた順)
import csv
import json
import sys

from llint_sexpr import SexprError, children, is_terminal, label, parse_all, surface, to_string


def load_connectives(path):
    with open(path, encoding="utf-8") as f:
        return {row["connective"]: row["type"] for row in csv.DictReader(f, delimiter="\t")}


def main():
    conns = load_connectives(sys.argv[1])
    try:
        docs = parse_all(sys.stdin.read())
    except SexprError as ex:
        print(f"llint_tree_split: invalid S-expression: {ex}", file=sys.stderr)
        print("Next: rerun llint_text_tree.sh (the LLM output varies), or fix the S-expression by hand.", file=sys.stderr)
        sys.exit(1)
    props, graphs, order, unknown = [], [], [], []

    def add_graph(gtype, members, conn=None):
        gid = f"g{len(graphs) + 1}"
        graphs.append({"kind": "graph", "id": gid, "type": gtype, "members": members, **({"conn": conn} if conn else {})})
        order.append(gid)
        return gid

    def clause(c):
        kids = children(c) if label(c) == "CLAUSE" else []
        conf = 1.0
        if kids and label(kids[0]) == "ASSERT":
            try:
                conf = float(children(kids[0])[0][0])
            except (IndexError, ValueError):
                conf = -1.0
            if not 0.0 <= conf <= 1.0:
                raise SexprError(f"ASSERT must hold a number in [0, 1]: {to_string(kids[0])}")
            kids = kids[1:]
        if not kids or label(kids[0]) != "PHRASE":
            raise SexprError(f"expected (CLAUSE ASSERT? PHRASE SUB ...), got {to_string(c)[:60]}")
        tree, subs = kids[0], kids[1:]
        sub_ids = [sub(s) for s in subs]
        pid = f"d{len(props) + 1}"
        props.append({"kind": "prop", "id": pid, "text": surface(tree), "conf": conf, "tree": to_string(tree)})
        order.append(pid)
        for conn, sid, inner in sub_ids:
            link(conn, sid, pid, inner)
        return pid

    def sub(s):
        if label(s) != "SUB" or len(children(s)) < 2 or not is_terminal(children(s)[0]):
            raise SexprError(f"expected (SUB (\"CONNECTIVE\") CLAUSE|AND SUB ...), got {to_string(s)[:60]}")
        conn, sc, inner = children(s)[0][0], children(s)[1], children(s)[2:]
        return conn, (conj(sc) if label(sc) == "AND" else clause(sc)), [sub(x) for x in inner]

    def conj(a):
        items = children(a)
        if len(items) < 2 or any(label(i) != "ITEM" for i in items):
            raise SexprError(f"expected (AND ITEM ITEM ...), got {to_string(a)[:60]}")
        members = []
        for i in items:
            kids = children(i)
            if kids and is_terminal(kids[0]):
                kids = kids[1:]  # 接続表現(て・し 等)は and そのもの
            if len(kids) != 1 or label(kids[0]) != "CLAUSE":
                raise SexprError(f"expected (ITEM (\"CONNECTIVE\")? CLAUSE), got {to_string(i)[:60]}")
            members.append(clause(kids[0]))
        return add_graph("and", members)

    def link(conn, src, dst, inner):
        # src → dst の矢印を張り、その矢印を支える節(inner)から矢印へ関係を張る
        rtype = conns.get(conn) or ("supports" if conn == "-" and dst.startswith("g") else None)
        if rtype is None:
            unknown.append(conn)
            for c2, s2, i2 in inner:
                link(c2, s2, dst, i2)  # 矢印が張れないときは、支える節を矢印の先に直接つなぐ
            return
        rid = add_graph(rtype, [src, dst], conn if conn != "-" else None)
        for c2, s2, i2 in inner:
            link(c2, s2, rid, i2)

    try:
        for d in docs:
            if label(d) != "DOC":
                raise SexprError("top level must be (DOC CLAUSE ...)")
            for c in children(d):
                clause(c)
    except SexprError as ex:
        print(f"llint_tree_split: {ex}", file=sys.stderr)
        print("Next: rerun llint_text_tree.sh, or fix the S-expression by hand.", file=sys.stderr)
        sys.exit(1)
    inner = {m for g in graphs for m in g["members"]}
    doc = {"kind": "graph", "id": "g0", "type": "doc", "members": [i for i in order if i not in inner]}
    for r in props + graphs + [doc]:
        sys.stdout.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"llint_tree_split: {len(props)} proposition(s), {len(graphs)} graph(s) + doc", file=sys.stderr)
    if unknown:
        print(f"llint_tree_split: WARNING: no graph for unknown connective(s): {', '.join(sorted(set(unknown)))}", file=sys.stderr)
        print("Next: add them to connectives.tsv if they carry a relation, then rerun.", file=sys.stderr)
    else:
        print("Next: confirm with llint_proposition_edit.sh, or check with llint_document_check.sh.", file=sys.stderr)


main()
