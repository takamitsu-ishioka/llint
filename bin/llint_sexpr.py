# S 式の読み書きと、句構造の木の操作。各ツールの .py から import する。
# 木: (ラベル 子 ...)。子は木か語(文字列)。語は空白を含まなければ裸で、含むなら "..." で書く。
# 日本語は主要部後置なので、木の主要部は最後の子とみなす(主要部の語 = 右端をたどった語)。
import re


class SexprError(Exception):
    pass


TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


def parse_all(src):
    """S 式の並びを読み、木(list)または語(str)のリストを返す。"""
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
            if not node or not isinstance(node[0], str):
                raise SexprError(f"a list must start with a label (at {pos})")
            (stack[-1] if stack else out).append(node)
            continue
        atom = quoted.replace('\\"', '"') if quoted is not None else bare
        if not stack:
            raise SexprError(f"bare atom outside a list: {atom!r}")
        stack[-1].append(atom)
    if stack:
        raise SexprError("unbalanced '(' at end of input")
    return out


def parse_one(src):
    trees = parse_all(src)
    if len(trees) != 1:
        raise SexprError(f"expected one tree, got {len(trees)}")
    return trees[0]


def to_string(t):
    if isinstance(t, str):
        return t if re.fullmatch(r'[^\s()"]+', t) else '"' + t.replace('"', '\\"') + '"'
    return "(" + " ".join(to_string(x) for x in t) + ")"


def label(t):
    return t[0]


def children(t):
    return t[1:]


def words(t):
    """木の語を左から並べる(yield)。"""
    if isinstance(t, str):
        return [t]
    return [w for c in children(t) for w in words(c)]


def surface(t):
    """人間が読むための文。語をそのままつなぐ(日本語は空白なし。英数字どうしの間だけ空白)。"""
    out = ""
    for w in words(t):
        if out and re.match(r"[A-Za-z0-9]", w) and re.search(r"[A-Za-z0-9]$", out):
            out += " "
        out += w
    return out


def head_word(t):
    """主要部の語(右端の子をたどる)。"""
    while not isinstance(t, str):
        kids = children(t)
        if not kids:
            return ""
        t = kids[-1]
    return t
