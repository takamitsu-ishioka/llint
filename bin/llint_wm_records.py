# 芯の (GRAPH ...)(stdin)を、検査器が読む JSON Lines の .wm に直す。llint_wm_records.sh から呼ばれる。
# 移行中のつなぎの部品。検査器が S 式を直接読むようになったら要らなくなる。
# 関係の戻し方(形だけで決める。README §4.1 の書き方の逆):
#   (IF (NOT B) (NOT A)) → requires [A, B]      (IF A (NOT B)) → contradicts [A, B]
#   (IF A B)             → supports [A, B]      (AND A B ...)  → and [A, B, ...]
# 検査器に無い形(OR・XOR・上の 2 つ以外の NOT)は、その関係ごと落とし、stderr に警告する。
#   落とした関係の中にしか現れない命題も出さない(否定された命題が「成り立つもの」として一致してしまうため)
# id は「.wm の名前:ハンドル」。ファイルに id は無いので、出力の間だけの名前。
import json
import sys

from llint_sexpr import SexprError, to_string
from llint_wm_graph import read_graph


class Unsupported(Exception):
    pass


def convert(name, roots, nodes):
    props, graphs, warnings = {}, {}, []
    rid = lambda h: f"{name}:{h}"

    def members_of(h):
        """(型, 子のハンドル)。検査器に無い形なら Unsupported。"""
        n = nodes[h]
        if n["kind"] == "AND":
            return "and", n["kids"]
        if n["kind"] != "IF":
            raise Unsupported(f"{n['kind']} cannot be expressed for the checker")
        a, b = n["kids"]
        neg = [nodes[x]["kids"][0] if nodes[x]["kind"] == "NOT" else None for x in (a, b)]
        if neg[0] and neg[1]:
            return "requires", [neg[1], neg[0]]
        if neg[1]:
            return "contradicts", [a, neg[1]]
        if neg[0]:
            raise Unsupported("(IF (NOT A) B) cannot be expressed for the checker")
        return "supports", [a, b]

    def collect(h, ps, gs):
        if nodes[h]["kind"] == "PROP":
            ps[h] = {"id": rid(h), "text": nodes[h]["text"], "conf": float(nodes[h]["degree"]),
                     "tree": to_string(nodes[h]["tree"])}
            return
        gtype, kids = members_of(h)
        if len(set(kids)) != len(kids):
            raise Unsupported(f"the same node appears twice in {gtype}")
        for k in kids:
            collect(k, ps, gs)
        gs[h] = {"id": rid(h), "type": gtype, "members": [rid(k) for k in kids]}

    for r in roots:
        ps, gs = {}, {}
        try:
            collect(r, ps, gs)
        except Unsupported as ex:
            warnings.append((r, str(ex)))
            continue
        props.update(ps)
        graphs.update(gs)
    return props, graphs, warnings


def describe(h, nodes):
    n = nodes[h]
    if n["kind"] == "PROP":
        return f"「{n['text']}」"
    return "(" + " ".join([n["kind"]] + [describe(k, nodes) for k in n["kids"]]) + ")"


def main():
    try:
        name, by, roots, nodes = read_graph(sys.stdin.read())
        props, graphs, warnings = convert(name, roots, nodes)
    except (SexprError, ValueError, SystemExit) as ex:  # read_graph は芯の誤りを SystemExit で知らせる
        print(f"llint_wm_records: {ex}", file=sys.stderr)
        print("Next: check the .wm file, then rerun.", file=sys.stderr)
        sys.exit(2)
    # 署名の書き方は S 式ではまだ決まっていないので、署名なしとして出す
    print(json.dumps({"kind": "meta", "name": name, "proposed_by": by, "signed_by": None}, ensure_ascii=False))
    for p in props.values():
        print(json.dumps({"kind": "prop", **p}, ensure_ascii=False))
    for g in graphs.values():
        print(json.dumps({"kind": "graph", **g}, ensure_ascii=False))
    for h, why in warnings:
        print(f"llint_wm_records: WARNING dropped {describe(h, nodes)}: {why}", file=sys.stderr)
    print(f"llint_wm_records: {name}: {len(props)} propositions, {len(graphs)} relations, {len(warnings)} dropped", file=sys.stderr)
    print("Next: give the output file to llint_document_check.sh as the world model.", file=sys.stderr)


if __name__ == "__main__":
    main()
