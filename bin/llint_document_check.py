# 文書の命題グラフ(stdin)を世界モデル(.wm)と照合し、飛躍・矛盾・未充足の前提を報告する。
# llint_document_check.sh から呼ばれる。LLM は使わない(決定的な従来アルゴリズム)。
# 「演繹は厳密に、一致はアバウトに」:
#   一致判定 = しきい値以上で最も近い .wm の命題(アバウト)。近さは 4 通り(引数 matcher で選ぶ):
#     text: 文の文字バイグラムの Jaccard 係数
#     w5h1: 両方が持つ 5W1H の欄ごとの Jaccard 係数の平均。片方にしか無い欄は比べない(指定なし=何でもよい)。
#           両方に 5W1H が無い・共通の欄が無いときは text で比べる
#     tree: 句の木(S 式)で比べる。節の木の右端の子を述語、残りの子を項とみなす(日本語は主要部後置)。
#           近さ = 0.6 × 述語どうしの近さ + 0.4 × 項どうしの近さ(各項の最も近い相手との平均を両方向で平均)。
#           語は内容語だけを使う(格助詞・係助詞・「です」等を除く)。否定は残し、「ません」は「ない」にそろえる。
#           両方に木が無いときは text で比べる
#     embed: 文の埋め込みベクトルのコサイン類似度(手元の多言語モデル、llint_embed.py)。言い換えを拾う(アバウト)。
#           ただし否定・肯定は木の述語から決定的に取り出し、食い違えば一致度 0 にする(厳密)。
#           文は木の表層(置き換え後の木なら置き換え後の表層)。木が無ければ text の文で、否定は比べない
#   置き換え(tree・embed のとき): .wm に「X は Y だ」の形の命題(主語 1 つ + 「だ/である/です」で終わる述語)があれば、
#     文書の命題の木の語 X を Y に置き換えた木も一致の候補にする。一致度には置き換えに使った命題の確信度を掛け、
#     どの命題で置き換えたか(via)を指摘に残す。X は 1 語のみ、置き換えは 1 段のみ(連鎖しない)
#   指示語(REF)は指示先に置き換えてから比べる(指示先は LLM が書き、llint_text_tree が本文にあることを検査済み)
#   照合規則 = 下の 4 つの規則をそのまま適用する(厳密)。一致度は指摘の確信度(score)に掛け合わせる
# 規則:
#   unsupported_inference: 文書の supports A→B に対し、.wm 上に対応する supports の経路が無い(飛躍)
#   unverifiable_inference: 同上で、A か B が .wm のどの命題にも一致しない(検査できない)
#   contradiction: .wm の contradicts で結ばれた 2 命題に、文書の命題がそれぞれ一致する(矛盾)
#   missing_premise: 文書の命題が一致した .wm の命題に requires があり、その先に一致する文書の命題が無い
#   unstated_assumption: 因果の鎖の根(文書の中で他の命題に支えられていないもの) X → Y が、ヒトの署名した .wm につながらない
#     X の conf(主張の度合い。推論の中で成り立つものとして置かれているか。話者の確信度ではない) を c とする。c = 1 は事実として述べた理由(ので)、c = 0 は純粋な仮定(もし〜ならば)
#     score = c × gap(X) + (1 − c) × gap(「X ならば Y」)。条件を主張していない分だけ、つながりの方を問う
#     再帰: 矢印 X → Y が文書の別の命題 Z に支えられていれば(Z → 矢印)、矢印の側は Z を根として同じ規則で検査する
#     gap: 署名済みの .wm に一致すれば 0、署名の無い .wm(AI が提案した常識など)にだけ一致すれば 1 − 確信度 × 一致度、
#       どこにも一致しなければ 1。Y が署名済みの命題に一致すれば、条件が何であれ Y は成り立つので「X ならば Y」の gap は 0
# 推論の指摘(飛躍・検査できない)の確信度は、つながりの主張の確かさ(1.0)× 一致度。A・B の conf は掛けない
#   (「X ならば Y」の X は仮定でも、つながりは主張している)
# .wm はカンマ区切りで複数与えられる。命題の id は全体で一意。meta の signed_by が null の .wm の命題は「署名なし」
import json
import re
import sys

from llint_records import BINARY_TYPES, RecordError, load_file, parse_lines, root
from llint_sexpr import children, is_terminal, leaf, parse_one, resolve, surface, to_string, words

STRENGTH = ("supports",)


def ptree(src):
    """命題の木を読み、指示語(REF)を指示先に置き換える。一致判定は指示先で行う。"""
    return resolve(parse_one(src))


def bigrams(text):
    s = re.sub(r"[\s\W_]+", "", text.lower())
    return {s[i:i + 2] for i in range(len(s) - 1)} or {s}


def sim(a, b):
    x, y = bigrams(a), bigrams(b)
    return len(x & y) / len(x | y) if x | y else 0.0


FUNCTION_WORDS = {"は", "が", "を", "に", "で", "と", "も", "の", "へ", "です", "ます", "だ", "こと", "なの"}
NORMALIZE = {"ません": "ない"}


def content(t):
    return "".join(NORMALIZE.get(w, w) for w in words(t) if w not in FUNCTION_WORDS)


def split_clause(tree):
    kids = children(tree)
    return (kids[-1], kids[:-1]) if kids else (tree, [])


def args_sim(xs, ys):
    if not xs or not ys:
        return None
    def one_way(aa, bb):
        return sum(max(sim(content(a), content(b)) for b in bb) for a in aa) / len(aa)
    return (one_way(xs, ys) + one_way(ys, xs)) / 2


def tree_sim(a, b):
    (pa, xa), (pb, xb) = split_clause(ptree(a)), split_clause(ptree(b))
    ps = sim(content(pa), content(pb))
    xs = args_sim(xa, xb)
    return ps if xs is None else 0.6 * ps + 0.4 * xs


COPULAS = {"だ", "である", "です"}


def isa_props(wm_props):
    """.wm から「X は Y だ」の形の命題を拾い、(X, Y の語の列, 命題) を返す。"""
    out = []
    for w in wm_props.values():
        if "tree" not in w:
            continue
        kids = children(ptree(w["tree"]))
        if len(kids) != 2:
            continue
        subj, pred = kids
        pw = words(pred)
        if not pw or pw[-1] not in COPULAS:
            continue
        xs = [x for x in words(subj) if x not in FUNCTION_WORDS]
        ys = [y for y in pw[:-1] if y not in FUNCTION_WORDS]
        if len(xs) == 1 and ys:
            out.append((xs[0], ys, w))
    return out


def substitute(t, x, ys):
    if is_terminal(t):
        return None
    out, changed = [t[0]], False
    for c in children(t):
        if is_terminal(c) and c[0].lower() == x.lower():
            out.extend(leaf(y) for y in ys)
            changed = True
        else:
            sub = substitute(c, x, ys)
            out.append(sub if sub is not None else c)
            changed = changed or sub is not None
    return out if changed else None


def variants(prop, isas):
    """命題そのものと、「X は Y だ」で置き換えた命題(1 段)を (命題, 係数, via) で返す。"""
    yield prop, 1.0, None
    if "tree" not in prop:
        return
    t = ptree(prop["tree"])
    for x, ys, w in isas:
        nt = substitute(t, x, ys)
        if nt is not None:
            yield {**prop, "tree": to_string(nt)}, w["conf"], w["id"]


NEGATIONS = ("ない", "ません", "ず", "ぬ", "なかった", "ませんでした")
EMBEDDER = None


def polarity(t):
    """述語(節の木の右端の子)に含まれる否定の数の偶奇。True = 否定。"""
    pred, _ = split_clause(ptree(t))
    pw = words(pred)
    return sum(1 for w in pw if w.endswith(NEGATIONS)) % 2 == 1


def embed_sim(a, b):
    global EMBEDDER
    if EMBEDDER is None:
        from llint_embed import Embedder
        EMBEDDER = Embedder()
    if "tree" in a and "tree" in b and polarity(a["tree"]) != polarity(b["tree"]):
        return 0.0
    return EMBEDDER.sim(sentence_of(a), sentence_of(b))


def sentence_of(p):
    """人が読む文。指示語は指示先に置き換える。"""
    return surface(ptree(p["tree"])) if "tree" in p else p["text"]


def prop_sim(a, b, matcher):
    if matcher == "embed":
        return embed_sim(a, b)
    if matcher == "tree" and "tree" in a and "tree" in b:
        return tree_sim(a["tree"], b["tree"])
    if matcher == "w5h1":
        fa, fb = a.get("w5h1", {}), b.get("w5h1", {})
        shared = [k for k in fa if k in fb]
        if shared:
            return sum(sim(fa[k], fb[k]) for k in shared) / len(shared)
    return sim(a["text"], b["text"])


def best_match(prop, wm_props, threshold, matcher, isas):
    best, score, via = None, 0.0, None
    for v, k, v_id in (variants(prop, isas) if matcher in ("tree", "embed") else [(prop, 1.0, None)]):
        for w in wm_props.values():
            if v_id == w["id"]:
                continue
            s = prop_sim(v, w, matcher) * k
            if s > score:
                best, score, via = w, s, v_id
    return (best, score, via) if best is not None and score >= threshold else (None, score, None)


def has_path(src, dst, wm_graphs):
    nxt = {}
    for g in wm_graphs.values():
        if g["type"] in STRENGTH:
            nxt.setdefault(g["members"][0], []).append(g["members"][1])
    seen, stack = set(), [src]
    while stack:
        v = stack.pop()
        if v == dst:
            return True
        if v in seen:
            continue
        seen.add(v)
        stack.extend(nxt.get(v, []))
    return False


def check(doc_props, doc_graphs, wm_props, wm_graphs, threshold, matcher):
    """文書の根の命題グラフから再帰的に下りて、各ノードに規則を当てる。命題(終端)には命題の規則、
    命題グラフ(非終端)には、子を先に検査してから、そのグラフの型の規則を当てる。"""
    match, vias = {}, {}
    isas = isa_props(wm_props)
    for d in doc_props.values():
        w, s, via = best_match(d, wm_props, threshold, matcher, isas)
        match[d["id"]] = (w, s)
        if via:
            vias[d["id"]] = via

    def why(*dids):
        used = [f"{d} は {vias[d]}「{wm_props[vias[d]]['text']}」で置き換えて一致" for d in dids if d in vias]
        return f"（{'; '.join(used)}）" if used else ""
    issues = []

    def issue(kind, doc_ref, wm_ref, score, msg):
        issues.append({"issue": kind, "doc": doc_ref, "wm": wm_ref, "score": round(score, 3), "message": msg})

    by_wm = {}
    for did, (w, s) in match.items():
        if w is not None:
            by_wm.setdefault(w["id"], []).append((did, s))
    wm_pairs = [g for g in wm_graphs.values() if g["type"] in BINARY_TYPES
                and all(m in wm_props for m in g["members"])]
    signed = {k: w for k, w in wm_props.items() if w["signed"]}
    unsigned = {k: w for k, w in wm_props.items() if not w["signed"]}
    # 文書の中で支えられているノード(命題でも矢印でもよい)と、その支え
    backers = {}
    for g in doc_graphs.values():
        if g["type"] in STRENGTH:
            backers.setdefault(g["members"][1], []).append(g["members"][0])

    def show(i):
        # 読む文と一致判定用の文。命題は文、矢印は〔X ならば Y〕、and は〔X かつ Y〕
        if i in doc_props:
            return doc_props[i]["text"], sentence_of(doc_props[i])
        g = doc_graphs[i]
        parts = [show(m) for m in g["members"]]
        sep = {"supports": "ならば", "and": "かつ"}.get(g["type"], f" {g['type']} ")
        return "〔" + sep.join(p[0] for p in parts) + "〕", sep.join(p[1] for p in parts)

    def quoted(i):
        return f"「{doc_props[i]['text']}」" if i in doc_props else show(i)[0]

    def conjuncts(i):
        # and を命題の並びに開く。命題でも and でもないものを含めば None
        if i in doc_props:
            return [i]
        if doc_graphs[i]["type"] != "and":
            return None
        out = []
        for m in doc_graphs[i]["members"]:
            c = conjuncts(m)
            if c is None:
                return None
            out += c
        return out

    def assertion(i):
        # 主張の度合い。and は最も弱い子に等しい(一つでも仮定なら、まとまりも仮定)
        if i in doc_props:
            return doc_props[i]["conf"]
        if doc_graphs[i]["type"] == "and":
            return min(assertion(m) for m in doc_graphs[i]["members"])
        return 1.0

    def gap(unit):
        if best_match(unit, signed, threshold, matcher, isas)[0] is not None:
            return 0.0, "署名済みの前提につながる"
        w, s, _ = best_match(unit, unsigned, threshold, matcher, isas)
        if w is not None:
            return 1 - w["conf"] * s, f"署名の無い {w['id']}「{w['text']}」（一致度 {s:.2f}）にだけつながる"
        return 1.0, "どの .wm にもつながらない"

    def ground(i):
        # 前提 i の根拠の欠け。文書の中で支えられていれば、その支えを検査するので 0
        if i in backers:
            return 0.0, f"文書の {', '.join(backers[i])} に支えられる"
        if i in doc_props:
            return gap(doc_props[i])
        g = doc_graphs[i]
        if g["type"] == "and":
            worst = max(((ground(m), m) for m in g["members"]), key=lambda x: x[0][0])
            (gm, wm_why), m = worst
            return gm, f"最も弱い子 {m}: {wm_why}"
        return gap({"id": i, "conf": 1.0, "text": show(i)[1]})

    def prop_rules(d):
        w, s = match[d]
        if w is None:
            return
        p = doc_props[d]
        for g in wm_pairs:
            need_id = g["members"][1]
            if g["type"] == "requires" and g["members"][0] == w["id"] and need_id not in by_wm:
                issue("missing_premise", d, f"{w['id']}->{need_id}", p["conf"] * s,
                      f"「{p['text']}」には前提「{wm_props[need_id]['text']}」が要るが、文書に無い{why(d)}")

    def inference(g):
        # 文書の supports [A, B] に、.wm 上で対応する経路があるか。A は命題か、命題の and
        a, b = g["members"]
        prem = conjuncts(a)
        if prem is None or b not in doc_props:
            return
        ends = prem + [b]
        missing = [x for x in ends if match[x][0] is None]
        ref, msg = f"{a}->{b}", f"{quoted(a)}→「{doc_props[b]['text']}」"
        if missing:
            issue("unverifiable_inference", ref, "", 1.0,
                  f"{msg}: 世界モデルに一致する命題が無い ({', '.join(missing)})")
            return
        wb, sb = match[b]
        if any(has_path(match[x][0]["id"], wb["id"], wm_graphs) for x in prem):
            return
        sa = min(match[x][1] for x in prem)
        wa = ",".join(match[x][0]["id"] for x in prem)
        issue("unsupported_inference", ref, f"{wa}->{wb['id']}", sa * sb,
              f"{msg}: 世界モデルに {wa} から {wb['id']} への経路が無い（飛躍）{why(*ends)}")

    def unstated(g):
        # 根 X(文書の中で支えられていない前提)から T への矢印。条件を主張していない分だけ、つながりの方を問う
        x, t = g["members"]
        if x in backers:
            return
        c = assertion(x)
        gx, why_x = ground(x)
        if t in doc_props and best_match(doc_props[t], signed, threshold, matcher, isas)[0] is not None:
            gc, why_c = 0.0, "結論が署名済みの前提につながる"
        elif g["id"] in backers:
            gc, why_c = 0.0, f"矢印は文書の {', '.join(backers[g['id']])} に支えられる（そちらを根として検査）"
        else:
            gc, why_c = gap({"id": f"{x}->{t}", "conf": 1.0, "text": f"{show(x)[1]}ならば{show(t)[1]}"})
        score = c * gx + (1 - c) * gc
        if score > 0:
            issue("unstated_assumption", f"{x}->{t}", "", score,
                  f"根{quoted(x)}（主張の度合い {c:.2f}）: {why_x}。"
                  f"{quoted(x)}ならば{quoted(t)}（仮定の度合い {1 - c:.2f}）: {why_c}")

    def props_under(i, acc):
        if i in doc_props:
            acc.setdefault(i)
        else:
            for m in doc_graphs[i]["members"]:
                props_under(m, acc)
        return acc

    def doc_rules(g):
        # 文書全体の規則: .wm の contradicts で結ばれた 2 命題に、文書の命題がそれぞれ一致する
        inside = props_under_graph(g)
        for w in wm_pairs:
            a, b = w["members"]
            if w["type"] != "contradicts" or a not in by_wm or b not in by_wm:
                continue
            for d1, s1 in by_wm[a]:
                for d2, s2 in by_wm[b]:
                    if d1 not in inside or d2 not in inside:
                        continue
                    p1, p2 = doc_props[d1], doc_props[d2]
                    issue("contradiction", f"{d1},{d2}", f"{a},{b}", p1["conf"] * p2["conf"] * s1 * s2,
                          f"「{p1['text']}」と「{p2['text']}」は世界モデル上で矛盾する{why(d1, d2)}")

    def props_under_graph(g):
        acc = {}
        for m in g["members"]:
            props_under(m, acc)
        return acc

    done = set()

    def visit(i):
        if i in done:
            return
        done.add(i)
        if i in doc_props:
            prop_rules(i)
            return
        g = doc_graphs[i]
        for m in g["members"]:
            visit(m)
        if g["type"] in STRENGTH:
            inference(g)
            unstated(g)

    def check_graph(g):
        for m in g["members"]:
            visit(m)
        doc_rules(g)

    check_graph(root(doc_props, doc_graphs))
    unmatched = [d for d, (w, _) in match.items() if w is None]
    return issues, match, unmatched, vias


def main():
    wm_paths, threshold, matcher, fmt = sys.argv[1].split(","), float(sys.argv[2]), sys.argv[3], sys.argv[4]
    try:
        wm_props, wm_graphs = {}, {}
        for path in wm_paths:
            meta, props, graphs = load_file(path)
            for k in list(props) + list(graphs):
                if k in wm_props or k in wm_graphs:
                    raise RecordError(f"{path}: id {k} is also in another .wm")
            for k, w in props.items():
                wm_props[k] = {**w, "signed": bool(meta and meta.get("signed_by"))}
            wm_graphs.update(graphs)
        _, doc_props, doc_graphs = parse_lines(sys.stdin, "stdin")
    except (RecordError, OSError) as ex:
        print(f"llint_document_check: {ex}", file=sys.stderr)
        print("Next: fix the reported record, then rerun.", file=sys.stderr)
        sys.exit(2)
    if not doc_props:
        print("llint_document_check: no propositions on stdin", file=sys.stderr)
        print("Next: pipe the output of llint_text_parse.sh (or llint_proposition_edit.sh) into this command.", file=sys.stderr)
        sys.exit(2)
    issues, match, unmatched, vias = check(doc_props, doc_graphs, wm_props, wm_graphs, threshold, matcher)
    issues.sort(key=lambda i: -i["score"])
    if fmt == "json":
        json.dump({"issues": issues,
                   "matches": {d: {"wm": (w["id"] if w else None), "sim": round(s, 3), "via": vias.get(d)}
                               for d, (w, s) in match.items()},
                   "unmatched": unmatched}, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write("issue\tdoc\twm\tscore\tmessage\n")
        for i in issues:
            sys.stdout.write(f"{i['issue']}\t{i['doc']}\t{i['wm']}\t{i['score']}\t{i['message']}\n")
    print(f"llint_document_check: {len(doc_props)} propositions, {len(match) - len(unmatched)} matched, "
          f"{len(issues)} issue(s), threshold {threshold}, matcher {matcher}", file=sys.stderr)
    if issues:
        print("Next: fix the document, or refine the world model (add conditions, split or merge propositions).", file=sys.stderr)
        sys.exit(1)
    print("Next: no issues. Unmatched propositions (if any) are not checked; consider adding them to the world model.", file=sys.stderr)


main()
