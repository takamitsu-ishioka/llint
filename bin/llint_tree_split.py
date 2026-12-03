# 文書の節構造(S 式, stdin)を命題と関係(JSON Lines)に分ける。llint_tree_split.sh から呼ばれる。LLM は使わない。
# 入力の文法(終端ノード・非終端ノードの形は llint_sexpr.py):
#   (DOC CLAUSE ...)
#   CLAUSE = (CLAUSE PHRASE SUB ...)       PHRASE はその節自身の句の木、SUB は従属節
#   SUB    = (SUB ("接続表現") CLAUSE)     例: (SUB ("れば") (CLAUSE (PHRASE ...)))
# 変換の規則(決定的):
#   1. 節 1 つ = 命題 1 つ。text は PHRASE の表層、tree は PHRASE の S 式(1 行)。id は文書に現れる順(従属節が先)に d1, d2, ...
#   2. 従属節 → 主節 の向きに、接続表現の型(connectives.tsv)の関係を張る
#   3. 表に無い接続表現は関係を張らず、stderr に警告する(表に足すのは人間の精錬)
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
    props, rels, unknown = [], [], []

    def clause(c):
        if label(c) != "CLAUSE" or not children(c) or label(children(c)[0]) != "PHRASE":
            raise SexprError(f"expected (CLAUSE PHRASE SUB ...), got {to_string(c)[:60]}")
        tree, subs = children(c)[0], children(c)[1:]
        sub_ids = []
        for s in subs:
            if label(s) != "SUB" or len(children(s)) != 2 or not is_terminal(children(s)[0]):
                raise SexprError(f"expected (SUB (\"CONNECTIVE\") CLAUSE), got {to_string(s)[:60]}")
            conn, sc = children(s)[0][0], children(s)[1]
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
            if label(d) != "DOC":
                raise SexprError("top level must be (DOC CLAUSE ...)")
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
