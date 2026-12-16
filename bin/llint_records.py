# LLint のレコード(JSON Lines)の読み込みと検査。各ツールの .py から import する。
# 命題グラフは係り受けの木と同じ形をしている:
#   命題      = 終端ノード。それ以上分けない 1 つの主張
#   命題グラフ = 非終端ノード。型(演算子)と、順序のある子(members)を持つ。子は命題か命題グラフ
#   文書      = 根の命題グラフ(型 doc)
# 1 行 1 レコード。kind は 3 種類:
#   {"kind": "meta", "name": "...", "proposed_by": "...", "signed_by": "..."|null}   (.wm の先頭に 0〜1 行)
#   {"kind": "prop", "id": "...", "text": "...", "conf": 0.0〜1.0, "w5h1": {...}, "tree": "..."}   命題
#     conf: 主張の度合い(推論の中で成り立つものとして置かれているか。話者の確信度ではない)
#     w5h1(省略可): 5W1H の構造。キーは who/what/when/where/why/how のうち必要なものだけ。値は文字列。
#     when には時だけでなく条件(「〜の場合」)も入れる。text は人間が読むための文のまま残す
#     tree(省略可): 命題の語のまとまりの木(S 式の文字列、形式は llint_sexpr.py)。主要部は右端
#     source(省略可): {"before": 前の段落, "text": 命題のある段落}。本文のまま。ヒトに問うときに見せる(llint_source_attach.sh)
#   {"kind": "graph", "id": "...", "type": "<GRAPH_TYPES>", "members": ["<id>", ...]}   命題グラフ
#     supports    [前提, 結論]  前提が結論を支える。因果(ので)と論理的帰結(ならば)を区別しない。両者は
#                 矢印の時間軸に対する角度の違いにすぎず、現実に角度 90°(時間を含まない純粋な論理)の例はほぼ無い
#     requires    [A, B]       A が成り立つには B が要る
#     contradicts [A, B]       向きを問わない
#     instance_of [A, B]       A は B の一例
#     and         [A, B, ...]  すべてそろって 1 つの単位(「A かつ B ならば C」の A かつ B)。2 つ以上
#     doc         [...]        文書全体。0〜1 個で、ほかのグラフの子にはならない。あれば、すべてのノードが doc から
#                              辿れなければならない。無ければ、どのグラフの子でもないノードを並べたものを根とみなす(root())
#   conn(省略可): 関係を張るもとになった本文の接続表現(「たら」など)。読み方を問うときに使う
#   子は命題でも命題グラフでもよい: [d3, g1] の supports は「g1 という矢印(X ならば Y)」を d3 が支える。
#   同じノードが複数のグラフの子になってよい(木ではなく有向非巡回グラフ)。id は命題とグラフを通して一意。循環は不可
# 命題は厳密に定義しない(一致判定はアバウトに行う)。
import json
import sys

from llint_sexpr import SexprError, parse_one

BINARY_TYPES = ("supports", "requires", "contradicts", "instance_of")
GRAPH_TYPES = BINARY_TYPES + ("and", "doc")
W5H1_KEYS = ("who", "what", "when", "where", "why", "how")


class RecordError(Exception):
    pass


def parse_lines(lines, source):
    """(meta, props, graphs) を返す。props・graphs は id → レコードの dict(現れた順)。"""
    meta, props, graphs, where = None, {}, {}, {}
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        at = f"{source}:{n}"
        try:
            r = json.loads(line)
        except json.JSONDecodeError as ex:
            raise RecordError(f"{at}: invalid JSON: {ex}")
        kind = r.get("kind")
        rid = r.get("id")
        if kind in ("prop", "graph"):
            if not isinstance(rid, str) or not rid:
                raise RecordError(f"{at}: {kind} needs an id")
            if rid in props or rid in graphs:
                raise RecordError(f"{at}: duplicate id: {rid}")
            where[rid] = at
        if kind == "meta":
            if meta is not None:
                raise RecordError(f"{at}: second meta record")
            meta = r
        elif kind == "prop":
            text = r.get("text")
            if not text:
                raise RecordError(f"{at}: prop needs text")
            conf = r.get("conf", 1.0)
            if not isinstance(conf, (int, float)) or not 0.0 <= conf <= 1.0:
                raise RecordError(f"{at}: conf must be a number in [0, 1]")
            props[rid] = {"id": rid, "text": text, "conf": float(conf)}
            frame = r.get("w5h1")
            if frame is not None:
                if not isinstance(frame, dict) or any(k not in W5H1_KEYS for k in frame) \
                        or any(not isinstance(v, str) or not v.strip() for v in frame.values()):
                    raise RecordError(f"{at}: w5h1 must map {'/'.join(W5H1_KEYS)} to non-empty strings")
                if frame:
                    props[rid]["w5h1"] = {k: frame[k] for k in W5H1_KEYS if k in frame}
            if r.get("source"):
                props[rid]["source"] = r["source"]
            tree = r.get("tree")
            if tree is not None:
                try:
                    parse_one(tree)
                except SexprError as ex:
                    raise RecordError(f"{at}: tree is not a valid S-expression: {ex}")
                props[rid]["tree"] = tree
        elif kind == "graph":
            gtype, members = r.get("type"), r.get("members")
            if gtype not in GRAPH_TYPES:
                raise RecordError(f"{at}: unknown graph type: {gtype}")
            if not isinstance(members, list) or any(not isinstance(m, str) for m in members):
                raise RecordError(f"{at}: members must be a list of ids")
            if gtype in BINARY_TYPES and len(members) != 2:
                raise RecordError(f"{at}: {gtype} has exactly 2 members, got {len(members)}")
            if gtype == "and" and len(members) < 2:
                raise RecordError(f"{at}: and has 2 or more members")
            if len(set(members)) != len(members):
                raise RecordError(f"{at}: a member appears twice")
            graphs[rid] = {"id": rid, "type": gtype, "members": list(members), **({"conn": r["conn"]} if r.get("conn") else {})}
        elif kind == "rel":
            raise RecordError(f"{at}: kind rel was replaced by kind graph "
                              '({"kind":"graph","id":...,"type":...,"members":[from, to]})')
        else:
            raise RecordError(f"{at}: unknown kind: {kind}")
    for g in graphs.values():
        for m in g["members"]:
            if m not in props and m not in graphs:
                raise RecordError(f"{where[g['id']]}: member is not a known prop or graph: {m}")
    docs = [g for g in graphs.values() if g["type"] == "doc"]
    if len(docs) > 1:
        raise RecordError(f"{where[docs[1]['id']]}: second doc graph")
    for g in graphs.values():
        if any(m in graphs and graphs[m]["type"] == "doc" for m in g["members"]):
            raise RecordError(f"{where[g['id']]}: a doc graph cannot be a member")
    # 子を辿って自分に戻れば循環
    state = {}

    def visit(i):
        if state.get(i) == 1:
            raise RecordError(f"{where[i]}: graph {i} contains itself through its members")
        if state.get(i) == 2 or i not in graphs:
            return
        state[i] = 1
        for m in graphs[i]["members"]:
            visit(m)
        state[i] = 2
    for i in graphs:
        visit(i)
    # doc があれば、すべてのノードは doc から辿れる(孤立したノードは検査から漏れるので不可)
    if docs:
        reach, stack = set(), [docs[0]["id"]]
        while stack:
            i = stack.pop()
            if i not in reach:
                reach.add(i)
                stack.extend(graphs[i]["members"] if i in graphs else [])
        lost = [i for i in list(props) + list(graphs) if i not in reach]
        if lost:
            raise RecordError(f"{where[docs[0]['id']]}: not reachable from the doc graph: {', '.join(lost[:10])}")
    return meta, props, graphs


def load_file(path):
    with open(path, encoding="utf-8") as f:
        return parse_lines(f, path)


def root(props, graphs):
    """根の命題グラフ(型 doc)。doc が無ければ、どのグラフの子でもないノードを現れた順に並べて作る。"""
    for g in graphs.values():
        if g["type"] == "doc":
            return g
    inner = {m for g in graphs.values() for m in g["members"]}
    return {"id": None, "type": "doc", "members": [i for i in list(props) + list(graphs) if i not in inner]}


def dump(meta, props, graphs, out=sys.stdout):
    if meta is not None:
        out.write(json.dumps(meta, ensure_ascii=False) + "\n")
    for p in props.values():
        out.write(json.dumps({"kind": "prop", **p}, ensure_ascii=False) + "\n")
    for g in graphs.values():
        out.write(json.dumps({"kind": "graph", **g}, ensure_ascii=False) + "\n")
