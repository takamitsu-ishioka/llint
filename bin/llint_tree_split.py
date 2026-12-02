# 文書の節構造(S 式, stdin)を命題と関係(JSON Lines)に分ける。llint_tree_split.sh から呼ばれる。LLM は使わない。
# 入力の文法:
#   (doc CLAUSE ...)
#   CLAUSE = (clause TREE SUB ...)      TREE はその節自身の句構造の木、SUB は従属節
#   SUB    = (sub 接続表現 CLAUSE)      例: (sub れば (clause (S ...)))
# 変換の規則(決定的):
#   1. 節 1 つ = 命題 1 つ。text は TREE の表層、tree は TREE の S 式。id は文書に現れる順(従属節が先)に d1, d2, ...
#   2. 従属節 → 主節 の向きに、接続表現の型(connectives.tsv)の関係を張る
#   3. 表に無い接続表現は関係を張らず、stderr に警告する(表に足すのは人間の精錬)
import csv
import json
import sys

from llint_sexpr import SexprError, children, label, parse_all, surface, to_string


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
    props, rels, unknown = [], [], []

    def clause(c):
        if isinstance(c, str) or label(c) != "clause" or not children(c) or isinstance(children(c)[0], str):
            raise SexprError(f"expected (clause TREE SUB ...), got {to_string(c)[:60]}")
        tree, subs = children(c)[0], children(c)[1:]
        sub_ids = []
        for s in subs:
            if isinstance(s, str) or label(s) != "sub" or len(children(s)) != 2 or not isinstance(children(s)[0], str):
                raise SexprError(f"expected (sub CONNECTIVE CLAUSE), got {to_string(s)[:60]}")
            conn, sc = children(s)
            sub_ids.append((conn, clause(sc)))
        pid = f"d{len(props) + 1}"
        props.append({"kind": "prop", "id": pid, "text": surface(tree), "conf": 1.0, "tree": to_string(tree)})
        for conn, sid in sub_ids:
            if conn in conns:
                rels.append({"kind": "rel", "from": sid, "to": pid, "type": conns[conn]})
            else:
                unknown.append(conn)
        return pid

    try:
        for d in docs:
            if isinstance(d, str) or label(d) != "doc":
                raise SexprError("top level must be (doc CLAUSE ...)")
            for c in children(d):
                clause(c)
    except SexprError as ex:
        print(f"llint_tree_split: {ex}", file=sys.stderr)
        print("Next: rerun llint_text_tree.sh, or fix the S-expression by hand.", file=sys.stderr)
        sys.exit(1)
    for r in props + rels:
        sys.stdout.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"llint_tree_split: {len(props)} proposition(s), {len(rels)} relation(s)", file=sys.stderr)
    if unknown:
        print(f"llint_tree_split: WARNING: no relation for unknown connective(s): {', '.join(sorted(set(unknown)))}", file=sys.stderr)
        print("Next: add them to connectives.tsv if they carry a relation, then rerun.", file=sys.stderr)
    else:
        print("Next: confirm with llint_proposition_edit.sh, or check with llint_document_check.sh.", file=sys.stderr)


main()
