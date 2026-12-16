# S 式の読み書きと、木の操作。各ツールの .py から import する。
# 形式(ヒトが決めた):
#   - ノードは木。終端ノードも木(子が無いだけ)
#   - CAR がシンボルなら非終端ノード: (PHRASE 子 ...)。シンボルは意味の分かる名前(PHRASE・CLAUSE・SUB・DOC)
#   - CAR が文字列なら終端ノード: ("データ")
#   例: 「データの量と質」 = (PHRASE ("データ") ("の") (PHRASE ("量") ("と") ("質")))
# 品詞のラベルは持たない。構造(どの語をまとめるか)は入れ子で表す。
# 指示語: (REF 本文の語 指示先) 例: (REF ("これ") (PHRASE ("検査")))。表層(words・surface)は本文の語、
#   resolve() は指示先に置き換えた木を返す(一致判定で使う)
# 日本語は主要部後置なので、句の主要部は最後の子とみなす。
# pretty() は 1 子 1 行・閉じ括弧も 1 行で書く(構造を目で追えるように)。
import re


class SexprError(Exception):
    pass


class Sym(str):
    """シンボル(裸で書く)。文字列(終端の語)は "..." で書く。"""


TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


def parse_all(src):
    """S 式の並びを読み、木(list)のリストを返す。"""
    pos, stack, out = 0, [], []
    src = src.strip()
    while pos < len(src):
        m = TOKEN.match(src, pos)
        if not m or m.end() == pos:
            raise SexprError(f"unexpected text at {pos}: {src[pos:pos + 20]!r}")
        pos = m.end()
        lp, rp, quoted, bare = m.groups()
        if lp:
            stack.append([])
            continue
        if rp:
            if not stack:
                raise SexprError(f"unbalanced ')' at {pos}")
            node = stack.pop()
            if not node:
                raise SexprError(f"empty list at {pos}")
            if isinstance(node[0], Sym):
                if any(not isinstance(c, list) for c in node[1:]):
                    raise SexprError(f"children of ({node[0]} ...) must be nodes (at {pos})")
            elif len(node) != 1:
                raise SexprError(f"a terminal node holds exactly one string (at {pos})")
            (stack[-1] if stack else out).append(node)
            continue
        if not stack:
            raise SexprError(f"atom outside a list at {pos}")
        stack[-1].append(quoted.replace('\\"', '"') if quoted is not None else Sym(bare))
    if stack:
        raise SexprError("unbalanced '(' at end of input")
    return out


def parse_one(src):
    trees = parse_all(src)
    if len(trees) != 1:
        raise SexprError(f"expected one tree, got {len(trees)}")
    return trees[0]


def leaf(word):
    return [str(word)]


def node(symbol, kids):
    return [Sym(symbol)] + list(kids)


def is_terminal(t):
    return not isinstance(t[0], Sym)


def label(t):
    return None if is_terminal(t) else str(t[0])


def children(t):
    return [] if is_terminal(t) else t[1:]


def atom(a):
    if isinstance(a, Sym):
        return str(a)
    return '"' + a.replace('"', '\\"') + '"'


def to_string(t):
    """1 行で書く。"""
    return "(" + " ".join(atom(c) if i == 0 else to_string(c) for i, c in enumerate(t)) + ")"


def pretty(t, indent=0):
    """1 子 1 行。終端ノードと、終端ノード 1 つだけを持つノードは 1 行に収める。"""
    pad = "  " * indent
    kids = children(t)
    if is_terminal(t) or (len(kids) == 1 and is_terminal(kids[0])):
        return pad + to_string(t)
    return "\n".join([pad + "(" + atom(t[0])] + [pretty(c, indent + 1) for c in kids] + [pad + ")"])


def words(t):
    """木の語(本文の語)を左から並べる。REF は本文の語だけを数える。"""
    if is_terminal(t):
        return [t[0]]
    if label(t) == "REF":
        return words(children(t)[0])
    return [w for c in children(t) for w in words(c)]


def resolve(t):
    """REF を指示先に置き換えた木。"""
    if is_terminal(t):
        return t
    if label(t) == "REF":
        return resolve(children(t)[1])
    return [t[0]] + [resolve(c) for c in children(t)]


def annotate(t):
    """REF を「本文の語〔＝指示先〕」にした木。指示先に置き換えると文が壊れることがあるので、読む文にはこちらを使う。"""
    if is_terminal(t):
        return t
    if label(t) == "REF":
        return [Sym("PHRASE"), annotate(children(t)[0]), ["〔＝" + surface(resolve(children(t)[1])) + "〕"]]
    return [t[0]] + [annotate(c) for c in children(t)]


def readable(t):
    """ヒトと LLM に見せる文。節の全体が指示語なら(省かれた結論 {です = …})、指示先だけを見せる。"""
    kids = children(t)
    return surface(resolve(t) if len(kids) == 1 and label(kids[0]) == "REF" else annotate(t))


def surface(t):
    """人間が読むための文。語をそのままつなぐ(日本語は空白なし。英数字どうしの間だけ空白)。"""
    out = ""
    for w in words(t):
        if out and re.match(r"[A-Za-z0-9]", w) and re.search(r"[A-Za-z0-9]$", out):
            out += " "
        out += w
    return out
