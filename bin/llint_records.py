# LLint のレコード(JSON Lines)の読み込みと検査。各ツールの .py から import する。
# 1 行 1 レコード。kind は 3 種類:
#   {"kind": "meta", "name": "...", "proposed_by": "...", "signed_by": "..."|null}   (.wm の先頭に 0〜1 行)
#   {"kind": "prop", "id": "...", "text": "...", "conf": 0.0〜1.0, "w5h1": {...}}   命題
#     w5h1(省略可): 5W1H の構造。キーは who/what/when/where/why/how のうち必要なものだけ。値は文字列。
#     when には時だけでなく条件(「〜の場合」)も入れる。text は人間が読むための文のまま残す
#     tree(省略可): 命題の語のまとまりの木(S 式の文字列、形式は llint_sexpr.py)。主要部は右端
#   {"kind": "rel",  "id": "<rel id>"(省略可), "from": "<id>", "to": "<id>", "type": "<REL_TYPES>"}  命題間の関係
#     関係も命題として扱える(命題グラフの再帰構造): from・to は命題の id のほか、id を持つ関係を指せる。
#     例: r2 の to が r1 なら、r2 は「r1 という矢印(X ならば Y)」を支える。id は命題と関係を通して一意。循環は不可
# 命題は厳密に定義しない(一致判定はアバウトに行う)。関係の向き: from が前提側、to が結論側。
# supports は因果(ので)と論理的帰結(ならば)を区別しない。両者は矢印の時間軸に対する角度の違いにすぎず、
# 現実に角度 90°(時間を含まない純粋な論理)の例はほぼ無い。条件か主張かは、from 側の命題の conf(主張の度合い。話者の確信度ではない)で表す。
# requires は「from が成り立つには to が要る」。contradicts は向きを問わない。
import json
import sys

from llint_sexpr import SexprError, parse_one

REL_TYPES = ("supports", "requires", "contradicts", "instance_of")
W5H1_KEYS = ("who", "what", "when", "where", "why", "how")


class RecordError(Exception):
    pass


def parse_lines(lines, source):
    meta, props, rels, rel_ids = None, {}, [], {}
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        where = f"{source}:{n}"
        try:
            r = json.loads(line)
        except json.JSONDecodeError as ex:
            raise RecordError(f"{where}: invalid JSON: {ex}")
        kind = r.get("kind")
        if kind == "meta":
            if meta is not None:
                raise RecordError(f"{where}: second meta record")
            meta = r
        elif kind == "prop":
            pid, text = r.get("id"), r.get("text")
            if not pid or not text:
                raise RecordError(f"{where}: prop needs id and text")
            if pid in props or pid in rel_ids:
                raise RecordError(f"{where}: duplicate prop id: {pid}")
            conf = r.get("conf", 1.0)
            if not isinstance(conf, (int, float)) or not 0.0 <= conf <= 1.0:
                raise RecordError(f"{where}: conf must be a number in [0, 1]")
            props[pid] = {"id": pid, "text": text, "conf": float(conf)}
            frame = r.get("w5h1")
            if frame is not None:
                if not isinstance(frame, dict) or any(k not in W5H1_KEYS for k in frame) \
                        or any(not isinstance(v, str) or not v.strip() for v in frame.values()):
                    raise RecordError(f"{where}: w5h1 must map {'/'.join(W5H1_KEYS)} to non-empty strings")
                if frame:
                    props[pid]["w5h1"] = {k: frame[k] for k in W5H1_KEYS if k in frame}
            tree = r.get("tree")
            if tree is not None:
                try:
                    parse_one(tree)
                except SexprError as ex:
                    raise RecordError(f"{where}: tree is not a valid S-expression: {ex}")
                props[pid]["tree"] = tree
        elif kind == "rel":
            if r.get("type") not in REL_TYPES:
                raise RecordError(f"{where}: unknown rel type: {r.get('type')}")
            rid = r.get("id")
            if rid is not None and (not isinstance(rid, str) or not rid or rid in props or rid in rel_ids):
                raise RecordError(f"{where}: rel id must be a non-empty string unique among props and rels: {rid}")
            if rid:
                rel_ids[rid] = len(rels)
            rels.append({"id": rid, "from": r.get("from"), "to": r.get("to"), "type": r["type"], "where": where})
        else:
            raise RecordError(f"{where}: unknown kind: {kind}")
    for rel in rels:
        for end in ("from", "to"):
            if rel[end] not in props and rel[end] not in rel_ids:
                raise RecordError(f"{rel['where']}: rel refers to unknown prop or rel: {rel[end]}")
    for rel in rels:
        # 関係が関係を指す鎖を辿り、自分に戻れば循環
        stack, seen = [e for e in (rel["from"], rel["to"]) if e in rel_ids], set()
        while stack:
            x = stack.pop()
            if x == rel["id"]:
                raise RecordError(f"{rel['where']}: rel {rel['id']} refers to itself through other rels")
            if x not in seen:
                seen.add(x)
                stack.extend(e for e in (rels[rel_ids[x]]["from"], rels[rel_ids[x]]["to"]) if e in rel_ids)
    return meta, props, rels


def load_file(path):
    with open(path, encoding="utf-8") as f:
        return parse_lines(f, path)


def dump(meta, props, rels, out=sys.stdout):
    if meta is not None:
        out.write(json.dumps(meta, ensure_ascii=False) + "\n")
    for p in props.values():
        out.write(json.dumps({"kind": "prop", **p}, ensure_ascii=False) + "\n")
    for r in rels:
        rec = {"kind": "rel", **({"id": r["id"]} if r.get("id") else {}), "from": r["from"], "to": r["to"], "type": r["type"]}
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
