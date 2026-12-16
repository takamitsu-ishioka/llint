# 世界モデル(.wm、カンマ区切りで複数可)を、LLM に渡す前提の文の一覧にする。各ツールの .py から import する。
# 命題はそのまま 1 つの前提にする。ただし矢印(supports・requires・contradicts)の端にある命題は、それ単独で主張されているとは限らない
# (「依存関係の問題が起きる」と「起きない」が、別々の矢印の端にあってよい)。矢印の方を 1 つの前提にし、端の命題は前提にしない。
from llint_records import RecordError, load_file
from llint_sexpr import parse_one, readable

ARROWS = {"supports": "「{}」ならば「{}」", "requires": "「{}」には「{}」が要る", "contradicts": "「{}」と「{}」は同時には成り立たない"}


def sentence(p):
    return readable(parse_one(p["tree"])) if "tree" in p else p["text"]


def load_premises(wm_paths):
    """[{"id": "P1"..., "wm": 世界モデルの id, "type": prop か矢印の型, "text": 文}]"""
    props, graphs = {}, {}
    for path in wm_paths.split(","):
        _, ps, gs = load_file(path)
        for i in [*ps, *gs]:
            if i in props or i in graphs:
                raise RecordError(f"{path}: id {i} is also in another .wm")
        props.update(ps)
        graphs.update(gs)
    arrows = {i: g for i, g in graphs.items() if g["type"] in ARROWS and all(m in props for m in g["members"])}
    ends = {m for g in arrows.values() for m in g["members"]}
    rows = [(i, "prop", sentence(p)) for i, p in props.items() if i not in ends]
    rows += [(i, g["type"], ARROWS[g["type"]].format(*(sentence(props[m]) for m in g["members"]))) for i, g in arrows.items()]
    return [{"id": f"P{n}", "wm": i, "type": k, "text": t} for n, (i, k, t) in enumerate(rows, 1)]
