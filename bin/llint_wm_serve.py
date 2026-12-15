# LLint の芯の試作(Python。あとで C++ に移す)。命令を 1 行 1 つの S 式で受け、答えを 1 行 1 つの S 式で返す。
# GUI・CLI・AI が同じ入口を使う。命令の一覧は COMMANDS。誤りは (ERROR ("...")) を返して続ける。
# ハンドル(n1, n2, ...)はこのプロセスの間だけ有効で、ファイルには書かない。
# 同じ中身のノードは同じハンドルになる(ハッシュコンシングと同じ考え: 中身が同じなら同じもの)。
import sys

from llint_sexpr import SexprError, children, is_terminal, label, leaf, node, parse_all, parse_one, to_string

RELATIONS = {"IF": 2, "NOT": 1, "AND": None, "OR": None, "XOR": None}  # None = 2 つ以上


class WmError(Exception):
    pass


def text_of(t):
    if not is_terminal(t):
        raise WmError(f"expected a terminal node like (\"...\"), got {to_string(t)}")
    return t[0]


class Core:
    def __init__(self):
        self.wm = None  # (名前, 提案者, 署名者, DOC の子のリスト)。署名者が空文字列なら未署名

    def load(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                trees = parse_all(f.read())
        except OSError as e:
            raise WmError(f"cannot read {path}: {e.strerror}")
        if len(trees) != 1 or label(trees[0]) != "WM":
            raise WmError("a .wm file holds exactly one (WM ...) tree")
        kids = children(trees[0])
        if len(kids) != 4 or label(kids[3]) != "DOC":
            raise WmError("expected (WM (\"name\") (\"proposed_by\") (\"signed_by\") (DOC ...)); "
                          "write (\"\") for signed_by if no human has signed it")
        roots = children(kids[3])
        for r in roots:
            self.check(r)
        self.wm = (text_of(kids[0]), text_of(kids[1]), text_of(kids[2]).strip(), roots)
        return node("OK", [leaf(self.wm[0]), leaf(str(len(roots)))])

    def check(self, t):
        lab = label(t)
        if lab == "PROP":
            k = children(t)
            if len(k) != 2 or label(k[0]) != "ASSERT" or len(children(k[0])) != 1:
                raise WmError(f"expected (PROP (ASSERT (\"degree\")) tree): {to_string(t)[:80]}")
            text_of(children(k[0])[0])
            return
        if lab not in RELATIONS:
            raise WmError(f"unknown node type {lab} (PROP or {', '.join(RELATIONS)})")
        n = RELATIONS[lab]
        k = children(t)
        if (n is not None and len(k) != n) or (n is None and len(k) < 2):
            raise WmError(f"({lab} ...) has a wrong number of children: {len(k)}")
        for c in k:
            self.check(c)

    def show(self):
        if self.wm is None:
            raise WmError("nothing loaded; send (LOAD (\"path\")) first")
        handles, items = {}, []

        def visit(t):
            key = to_string(t)
            if key in handles:
                return handles[key]
            kids = [visit(c) for c in children(t)] if label(t) != "PROP" else []
            h = f"n{len(handles) + 1}"
            handles[key] = h
            if label(t) == "PROP":
                degree, tree = children(t)
                items.append(node("PROP", [leaf(h), children(degree)[0], tree]))
            else:
                items.append(node(label(t), [leaf(h)] + [leaf(x) for x in kids]))
            return h

        roots = [visit(r) for r in self.wm[3]]
        return node("GRAPH", [leaf(self.wm[0]), leaf(self.wm[1]), leaf(self.wm[2]), node("ROOTS", [leaf(r) for r in roots])] + items)


def handle_line(core, line):
    cmd = parse_one(line)
    if is_terminal(cmd):
        raise WmError("a command is (NAME args ...)")
    name, args = label(cmd), children(cmd)
    if name == "LOAD" and len(args) == 1:
        return core.load(text_of(args[0]))
    if name == "SHOW" and not args:
        return core.show()
    raise WmError(f"unknown command or wrong arguments: {line.strip()[:60]} (commands: (LOAD (\"path\")), (SHOW))")


def main():
    core = Core()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            out = handle_line(core, line)
        except (SexprError, WmError) as e:
            out = node("ERROR", [leaf(str(e))])
            print(f"llint_wm_serve: {e}", file=sys.stderr)
        print(to_string(out), flush=True)


if __name__ == "__main__":
    main()
