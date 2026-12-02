# LLM の出力(stdin)から (doc ...) の S 式を取り出して stdout に出す。llint_text_tree.sh から呼ばれる。
# LLM は前置き・コードフェンス・途中での言い直し(「Wait, ...」の後にもう一度出す)を付けることがある。
# 後ろから見て、S 式として正しく読める最初の (doc ...) を採る(言い直した版を優先する)。
import sys

from llint_sexpr import SexprError, label, parse_all, to_string


def main():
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
        if len(trees) == 1 and label(trees[0]) == "doc":
            if len(starts) > 1:
                print(f"llint_text_tree: WARNING: the LLM produced {len(starts)} versions; "
                      f"using the last valid one (#{len(starts) - n})", file=sys.stderr)
            sys.stdout.write(to_string(trees[0]) + "\n")
            return
    print("llint_text_tree: the LLM returned no valid (doc ...)", file=sys.stderr)
    print("Next: rerun; the output varies.", file=sys.stderr)
    sys.exit(1)


main()
