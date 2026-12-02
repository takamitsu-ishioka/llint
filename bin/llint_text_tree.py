# llint_text_tree.sh の下請け。モードは第 1 引数で選ぶ(どれも stdin → stdout)。
#   split:   文書を段落に分け、1 行 1 段落の JSON 文字列で出す。見出し(#)・区切り線(---)は主張ではないので捨て、
#            強調の ** は外す。長い文書を一度に渡すと LLM が括弧の数を誤るので、段落ごとに LLM に渡すため
#   extract: LLM の出力から (doc ...) の S 式を取り出す。LLM は前置き・コードフェンス・言い直し(「Wait, ...」の後に
#            もう一度出す)を付けることがある。後ろから見て、S 式として正しく読める最初の (doc ...) を採る
#   join:    1 行 1 個の (doc ...) を、文書順に 1 つの (doc ...) にまとめる
import json
import re
import sys

from llint_sexpr import SexprError, children, label, parse_all, to_string


def split():
    text = sys.stdin.read()
    for para in re.split(r"\n\s*\n", text):
        lines = [l for l in para.splitlines() if l.strip() and not re.match(r"\s*(#|-{3,}\s*$)", l)]
        p = re.sub(r"\*\*", "", " ".join(l.strip() for l in lines)).strip()
        if p:
            print(json.dumps(p, ensure_ascii=False))


def extract():
    raw = sys.stdin.read()
    starts = [i for i in range(len(raw)) if raw.startswith("(doc", i)]
    for n, i in enumerate(reversed(starts)):
        depth = 0
        for j in range(i, len(raw)):
            depth += {"(": 1, ")": -1}.get(raw[j], 0)
            if depth == 0:
                break
        else:
            continue
        try:
            trees = parse_all(raw[i:j + 1])
        except SexprError:
            continue
        if len(trees) == 1 and label(trees[0]) == "doc" and raw[j + 1:].count(")") <= raw[j + 1:].count("("):
            if len(starts) > 1:
                print(f"llint_text_tree: WARNING: the LLM produced {len(starts)} versions; "
                      f"using the last valid one (#{len(starts) - n})", file=sys.stderr)
            sys.stdout.write(to_string(trees[0]) + "\n")
            return
    print("llint_text_tree: the LLM returned no valid (doc ...)", file=sys.stderr)
    sys.exit(1)


def join():
    clauses = []
    for line in sys.stdin:
        if line.strip():
            clauses.extend(children(parse_all(line)[0]))
    sys.stdout.write(to_string(["doc"] + clauses) + "\n")


{"split": split, "extract": extract, "join": join}[sys.argv[1]]()
