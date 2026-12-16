# 読み方が 2 通り以上ある所を命題グラフから拾い、選ばれた読み方を当てはめる。llint_reading_*.py から import する。決定的。
#   procedure: 「A たら B」は、手順(A の次に B)か、推論(A だから B)か
#   structure: 同じ結論に 2 つの前提が付いている所は、並列・そろって 1 つ・鎖 のどれか
#   link     : 接続の言葉が無いが、理由と結論か(候補は llint_link_propose.sh が挙げる)
#   ref      : 指示語が何を指すか(推論に使われている命題だけ)
# ほかのグラフの子になっている矢印(矢印を支える節がある所)は、形を変えると意味がずれるので問わない。
from llint_sexpr import children, is_terminal, label, node, leaf, parse_one, readable, resolve, surface, to_string


def sentence(p):
    return readable(parse_one(p["tree"])) if "tree" in p else p["text"]


def refs(t, path=()):
    """木の中の REF を (場所, 木) で返す。"""
    if is_terminal(t):
        return
    if label(t) == "REF":
        yield path, t
        return
    for n, c in enumerate(children(t), 1):
        yield from refs(c, path + (n,))


def sites(props, graphs):
    """読み方を問う所の一覧。options は [{"reading", "label"}]。key は文で作る(id は文書を直すと変わるため)。"""
    inner = {m for g in graphs.values() if g["type"] != "doc" for m in g["members"]}
    sup = [g for g in graphs.values() if g["type"] == "supports"]
    for g in sup:
        a, b = g["members"]
        if g.get("conn") == "たら" and g["id"] not in inner and a in props and b in props:
            x, y = props[a]["text"], props[b]["text"]
            yield {"kind": "procedure", "key": ["procedure", x, y], "graph": g["id"], "text": f"「{x}」たら「{y}」",
                   "options": [{"reading": "procedure", "label": "手順（前のことをしてから、次のことをする）"},
                               {"reading": "inference", "label": "推論（前のことが成り立つから、次のことが言える）"}]}
    for c in props:
        to = [g for g in sup if g["members"][1] == c]
        if len(to) == 2 and all(g["id"] not in inner and g["members"][0] in props for g in to):
            a, b = (sentence(props[g["members"][0]]) for g in to)
            y = sentence(props[c])
            yield {"kind": "structure", "key": ["structure", a, b, y], "graphs": [g["id"] for g in to],
                   "text": f"A「{a}」\nB「{b}」\nC「{y}」",
                   "options": [{"reading": "parallel", "label": "A だけでも C、B だけでも C"},
                               {"reading": "and", "label": "A と B がそろって、はじめて C"},
                               {"reading": "chain_ab", "label": "A だから B、B だから C"},
                               {"reading": "chain_ba", "label": "B だから A、A だから C"}]}
    used, stack = set(), [m for g in sup for m in g["members"]]
    while stack:
        i = stack.pop()
        if i not in used:
            used.add(i)
            stack += graphs[i]["members"] if i in graphs else []
    for i, p in props.items():
        if i in used and "tree" in p:
            for path, r in refs(parse_one(p["tree"])):
                word, to = surface(children(r)[0]), surface(resolve(children(r)[1]))
                clause, text = p["text"], f"「{p['text']}」の「{word}」"
                if word == p["text"]:  # 省かれた結論。「です」だけでは見分けられないので、理由の文を鍵にする
                    clause = next((sentence(props[g["members"][0]]) for g in sup if g["members"][1] == i and g["members"][0] in props), clause)
                    text = f"「{clause}」から「{word}」。省かれている結論"
                yield {"kind": "ref", "key": ["ref", clause, word], "prop": i, "path": list(path), "word": word,
                       "text": text, "options": [{"reading": to, "label": to}]}


def source(props, s, graphs):
    """問いに添える本文。指示語は前の段落を指すこともあるので、前の段落も付ける。"""
    i = s["prop"] if s["kind"] == "ref" else graphs[s["graph"] if s["kind"] == "procedure" else s["graphs"][0]]["members"][1]
    src = props[i].get("source")
    return src and "\n".join(t for t in ([src["before"]] if s["kind"] == "ref" else []) + [src["text"]] if t)


def latest(log, by):
    """ヒトの選択のうち、最後のもの。key → reading(あとで・どれでもない は入れない)。"""
    return {tuple(e["key"]): e["reading"] for e in log if e["by"] == by and e["decision"] == "choose"}


def apply(props, graphs, chosen):
    """選ばれた読み方を当てはめる。当てはめた数を返す。"""
    n = 0
    for s in list(sites(props, graphs)):
        r = chosen.get(tuple(s["key"]))
        if r is None:
            continue
        n += 1
        if s["kind"] == "procedure" and r == "procedure":
            del graphs[s["graph"]]
        elif s["kind"] == "structure" and r != "parallel":
            g1, g2 = (graphs[i] for i in s["graphs"])
            a, b, c = g1["members"][0], g2["members"][0], g1["members"][1]
            if r == "chain_ab":
                g1["members"] = [a, b]
            elif r == "chain_ba":
                g2["members"] = [b, a]
            elif r == "and":
                g1.update(type="and", members=[a, b])
                g1.pop("conn", None)
                g2["members"] = [g1["id"], c]
        elif s["kind"] == "ref":
            t = parse_one(props[s["prop"]]["tree"])
            at = t
            for k in s["path"]:
                at = at[k]
            if surface(resolve(children(at)[1])) != r:
                at[2] = node("PHRASE", [leaf(r)])
                props[s["prop"]]["tree"] = to_string(t)
    ids = {p["text"]: i for i, p in reversed(list(props.items()))}  # 同じ文が 2 つあれば、先に出たもの
    for key, r in chosen.items():  # 接続の言葉が無い推論。候補は LLM が挙げるので sites には出ない
        if key[0] == "link" and r == "supports" and key[1] in ids and key[2] in ids:
            n += 1
            g = f"g{1 + max((int(i[1:]) for i in graphs if i[1:].isdigit()), default=0)}"
            graphs[g] = {"id": g, "type": "supports", "members": [ids[key[1]], ids[key[2]]]}
    # doc の子を作り直す: どのグラフの子でもないノードを、命題の番号の順に並べる
    docs = [g for g in graphs.values() if g["type"] == "doc"]
    if n and docs:
        doc = docs[0]
        inner = {m for g in graphs.values() if g is not doc for m in g["members"]}
        order = {i: k for k, i in enumerate(props)}

        def last(i):
            return order[i] if i in order else max(last(m) for m in graphs[i]["members"])
        doc["members"] = sorted((i for i in [*props, *graphs] if i not in inner and i != doc["id"]), key=last)
    return n
