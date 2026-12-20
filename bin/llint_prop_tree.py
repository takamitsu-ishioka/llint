# llint_prop_tree.sh の下請け。モードは第 1 引数(どちらも stdin → stdout)。
#   number:                    1 行 1 文を "番号<TAB>文" にする。空行・重複は捨てる
#   build <番号付きの文> <失敗した行を書くファイル>: LLM の答え("番号<TAB>括弧でまとめた語")を検査し、"文<TAB>S 式" を出す
# 役割の分け方: 語の切り方とまとめ方は LLM、検査・括弧の補修・空白の復元・S 式の組み立ては Python。
# 検査: 木を surface() で文に戻したものが、元の文と 1 文字も違わないこと。文の署名を、木にした後も引き継げるようにするため。
import re
import sys

from llint_sexpr import Sym, is_terminal, leaf, node, surface, to_string


def number():
    seen = list(dict.fromkeys(l.rstrip("\r\n") for l in sys.stdin if l.strip()))
    for i, t in enumerate(seen, 1):
        if re.search(r'[()"\\\t]', t):
            sys.exit(f"llint_prop_tree: ASCII ( ) \" \\ and tab cannot be used in a sentence: {t}")
        print(f"{i}\t{t}")


def group(body):
    """語と括弧を PHRASE の木にする。対応の無い ) は捨て、閉じ忘れは行末で閉じる。"""
    stack = [[]]
    def close():
        kids = stack.pop()
        if kids:
            stack[-1].append(kids[0] if len(kids) == 1 else node("PHRASE", kids))
    for t in re.findall(r"[()]|[^\s()]+", body):
        if t == "(":
            stack.append([])
        elif t == ")":
            if len(stack) > 1:
                close()
        else:
            stack[-1].append(leaf(t))
    while len(stack) > 1:
        close()
    top = stack[0]
    return top[0] if len(top) == 1 and not is_terminal(top[0]) else node("PHRASE", top)


def restore_spaces(tree, text):
    """元の文にある空白を、直前の語の後ろに付ける。英数字どうしの間の 1 個は surface() が補うので付けない。"""
    pos = 0

    def walk(t):
        nonlocal pos
        if not is_terminal(t):
            return [Sym(t[0])] + [walk(c) for c in t[1:]]
        word = ""
        for ch in t[0]:
            while pos < len(text) and text[pos].isspace():
                word += text[pos]
                pos += 1
            if pos >= len(text) or text[pos] != ch:
                raise ValueError(f"words differ from the sentence near {text[max(0, pos - 5):pos + 8]!r}")
            word += ch
            pos += 1
        end = pos
        while end < len(text) and text[end].isspace():
            end += 1
        gap = text[pos:end]
        if gap and not (gap == " " and re.match(r"[A-Za-z0-9]", text[end:]) and re.search(r"[A-Za-z0-9]$", word)):
            word += gap
        pos = end
        return leaf(word)

    out = walk(tree)
    if pos != len(text):
        raise ValueError(f"words are missing from the end: {text[pos:][:20]!r}")
    if surface(out) != text:
        raise ValueError("the tree does not read back as the sentence (a word made of letters or digits was cut)")
    return out


def build(want_path, failed_path):
    with open(want_path, encoding="utf-8") as f:
        want = dict(l.rstrip("\n").split("\t", 1) for l in f)
    got = {}
    for line in sys.stdin:
        n, _, body = line.strip().partition("\t")
        if n in want and body:
            got[n] = body
    with open(failed_path, "w", encoding="utf-8") as bad:
        for n, text in want.items():
            try:
                if n not in got:
                    raise ValueError("no answer for this line")
                print(f"{text}\t{to_string(restore_spaces(group(got[n]), text))}")
            except ValueError as e:
                bad.write(f"{n}\t{text}\n")
                print(f"llint_prop_tree: line {n}: {e}", file=sys.stderr)


if sys.argv[1] == "number":
    number()
else:
    build(sys.argv[2], sys.argv[3])
