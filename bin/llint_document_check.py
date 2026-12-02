# 文書の命題グラフ(stdin)を世界モデル(.wm)と照合し、飛躍・矛盾・未充足の前提を報告する。
# llint_document_check.sh から呼ばれる。LLM は使わない(決定的な従来アルゴリズム)。
# 「演繹は厳密に、一致はアバウトに」:
#   一致判定 = しきい値以上で最も近い .wm の命題(アバウト)。近さは 2 通り(引数 matcher で選ぶ):
#     text: 文の文字バイグラムの Jaccard 係数
#     w5h1: 両方が持つ 5W1H の欄ごとの Jaccard 係数の平均。片方にしか無い欄は比べない(指定なし=何でもよい)。
#           両方に 5W1H が無い・共通の欄が無いときは text で比べる
#     tree: 句構造の木(S 式)で比べる。節の木の右端の子を述語、残りの子を項とみなす(日本語は主要部後置)。
#           近さ = 0.6 × 述語どうしの近さ + 0.4 × 項どうしの近さ(各項の最も近い相手との平均を両方向で平均)。
#           語は内容語だけを使う(格助詞・係助詞・「です」等を除く)。否定は残し、「ません」は「ない」にそろえる。
#           両方に木が無いときは text で比べる
#   照合規則 = 下の 4 つの規則をそのまま適用する(厳密)。一致度は指摘の確信度(score)に掛け合わせる
# 規則:
#   unsupported_inference: 文書の implies/causes A→B に対し、.wm 上に対応する implies/causes の経路が無い(飛躍)
#   unverifiable_inference: 同上で、A か B が .wm のどの命題にも一致しない(検査できない)
#   contradiction: .wm の contradicts で結ばれた 2 命題に、文書の命題がそれぞれ一致する(矛盾)
#   missing_premise: 文書の命題が一致した .wm の命題に requires があり、その先に一致する文書の命題が無い
import json
import re
import sys

from llint_records import RecordError, load_file, parse_lines
from llint_sexpr import children, parse_one, words

STRENGTH = ("implies", "causes")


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
    (pa, xa), (pb, xb) = split_clause(parse_one(a)), split_clause(parse_one(b))
    ps = sim(content(pa), content(pb))
    xs = args_sim(xa, xb)
    return ps if xs is None else 0.6 * ps + 0.4 * xs


def prop_sim(a, b, matcher):
    if matcher == "tree" and "tree" in a and "tree" in b:
        return tree_sim(a["tree"], b["tree"])
    if matcher == "w5h1":
        fa, fb = a.get("w5h1", {}), b.get("w5h1", {})
        shared = [k for k in fa if k in fb]
        if shared:
            return sum(sim(fa[k], fb[k]) for k in shared) / len(shared)
    return sim(a["text"], b["text"])


def best_match(prop, wm_props, threshold, matcher):
    best, score = None, 0.0
    for w in wm_props.values():
        s = prop_sim(prop, w, matcher)
        if s > score:
            best, score = w, s
    return (best, score) if best is not None and score >= threshold else (None, score)


def has_path(src, dst, rels):
    nxt = {}
    for r in rels:
        if r["type"] in STRENGTH:
            nxt.setdefault(r["from"], []).append(r["to"])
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


def check(doc_props, doc_rels, wm_props, wm_rels, threshold, matcher):
    match = {}
    for d in doc_props.values():
        w, s = best_match(d, wm_props, threshold, matcher)
        match[d["id"]] = (w, s)
    issues = []

    def issue(kind, doc_ref, wm_ref, score, msg):
        issues.append({"issue": kind, "doc": doc_ref, "wm": wm_ref, "score": round(score, 3), "message": msg})

    for r in doc_rels:
        if r["type"] not in STRENGTH:
            continue
        (wa, sa), (wb, sb) = match[r["from"]], match[r["to"]]
        a, b = doc_props[r["from"]], doc_props[r["to"]]
        base = a["conf"] * b["conf"]
        if wa is None or wb is None:
            missing = [x["id"] for x, w in ((a, wa), (b, wb)) if w is None]
            issue("unverifiable_inference", f"{a['id']}->{b['id']}", "", base,
                  f"「{a['text']}」→「{b['text']}」: 世界モデルに一致する命題が無い ({', '.join(missing)})")
        elif not has_path(wa["id"], wb["id"], wm_rels):
            issue("unsupported_inference", f"{a['id']}->{b['id']}", f"{wa['id']}->{wb['id']}", base * sa * sb,
                  f"「{a['text']}」→「{b['text']}」: 世界モデルに {wa['id']} から {wb['id']} への経路が無い（飛躍）")

    by_wm = {}
    for did, (w, s) in match.items():
        if w is not None:
            by_wm.setdefault(w["id"], []).append((did, s))
    for r in wm_rels:
        if r["type"] == "contradicts" and r["from"] in by_wm and r["to"] in by_wm:
            for d1, s1 in by_wm[r["from"]]:
                for d2, s2 in by_wm[r["to"]]:
                    p1, p2 = doc_props[d1], doc_props[d2]
                    issue("contradiction", f"{d1},{d2}", f"{r['from']},{r['to']}", p1["conf"] * p2["conf"] * s1 * s2,
                          f"「{p1['text']}」と「{p2['text']}」は世界モデル上で矛盾する")
        if r["type"] == "requires" and r["from"] in by_wm and r["to"] not in by_wm:
            need = wm_props[r["to"]]
            for d, s in by_wm[r["from"]]:
                p = doc_props[d]
                issue("missing_premise", d, f"{r['from']}->{r['to']}", p["conf"] * s,
                      f"「{p['text']}」には前提「{need['text']}」が要るが、文書に無い")

    unmatched = [d for d, (w, _) in match.items() if w is None]
    return issues, match, unmatched


def main():
    wm_path, threshold, matcher, fmt = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4]
    try:
        _, wm_props, wm_rels = load_file(wm_path)
        _, doc_props, doc_rels = parse_lines(sys.stdin, "stdin")
    except (RecordError, OSError) as ex:
        print(f"llint_document_check: {ex}", file=sys.stderr)
        print("Next: fix the reported record, then rerun.", file=sys.stderr)
        sys.exit(2)
    if not doc_props:
        print("llint_document_check: no propositions on stdin", file=sys.stderr)
        print("Next: pipe the output of llint_text_parse.sh (or llint_proposition_edit.sh) into this command.", file=sys.stderr)
        sys.exit(2)
    issues, match, unmatched = check(doc_props, doc_rels, wm_props, wm_rels, threshold, matcher)
    issues.sort(key=lambda i: -i["score"])
    if fmt == "json":
        json.dump({"issues": issues,
                   "matches": {d: {"wm": (w["id"] if w else None), "sim": round(s, 3)} for d, (w, s) in match.items()},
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
