# llint_text_tree.sh の下請け。モードは第 1 引数で選ぶ(どれも stdin → stdout)。
#   split:              文書を段落に分け、1 行 1 段落の JSON 文字列で出す。見出し(#)・区切り線(---)は主張ではないので捨て、
#                       強調の ** は外す
#   build <段落ファイル> <文書ファイル>: LLM が返した行(下記)を検査・補修し、(DOC ...) の S 式 1 行にする。直せない誤りは stderr に出して終了コード 1
#   join:               1 行 1 個の (DOC ...) を、文書順に 1 つの (DOC ...) にまとめ、pretty print する
# 役割の分け方: 判断(語の切り方・語のまとめ方・どの節がどの節に係るか)は LLM、手順(検査・補修・S 式の組み立て)は Python。
# LLM の行の文法(タブ区切り、1 行 1 節):
#   <節id> <親の節id か -> <接続表現 か -> <主張の度合い> <本文>
#     親が - なら主節。従属節は、親につなぐ接続表現(れば・ので 等)を書く
#     親を cX->cY と書くと、節は「cX が cY を支える」という矢印そのものを支える(命題グラフの再帰構造)。
#       例: 「検査は短い。これを先に済ませれば、待ちは場所を問わない」の「検査は短い」は c2->c1 を支える。
#       文をまたぐので接続表現が無いことが多く、そのときは - と書く。S 式では矢印の SUB の中に SUB を入れ子にする
#     主張の度合い(0〜1): 推論の中で、その節が成り立つものとして置かれているか(1、ので)、仮定として置かれているか(0、もし〜ならば)。
#       話者の確信度(と思う・らしい)は含めない(推論の正しさに関わらない)。
#       判断なので LLM が節ごとに決める(接続表現の表で決め打ちしない)。S 式では (CLAUSE (ASSERT ("0.9")) PHRASE SUB ...)
#     本文は語を空白で区切り、まとまりを ( ) で囲む。例: ((情報 と 自由) の 欠如) に 由来 する
#     指示語は {本文の語 = 指示先} と書く。例: {これ = 検査} を 先に 片付けて しまえ。S 式では (REF ("これ") (PHRASE ("検査")))
#     結論が省かれた文(「(辛いのは)…が重なるからです」)の主節は {です = 診察待ち が 辛い} と書く。「です」だけの節は受け付けない
#   <aN> <親> <接続表現> - &   AND の行: そろって初めて親を支える節のまとまり(「検査が 終わってい て 来院してい れば」)。
#     本文の代わりに & と書き、主張の度合いは - 。まとまりの節は親の列にこの id を書き、接続表現(て・し 等)は - でもよい。
#     S 式では (SUB ("れば") (AND (ITEM ("て") CLAUSE) (ITEM CLAUSE)))。命題グラフでは型 and になる
#   skip - - - <語 語 ...>   どの命題にも入れない語(談話標識・分裂文の「〜なのは」等)。捨てたことが stderr に残る
# 括弧の数え間違いはスクリプトの仕事: 行ごとに、対応の無い ) は捨て、閉じ忘れは行末で閉じる(補修したことを stderr に出す)
# 検査(決定的): (1) 全行の語と接続表現の文字の集まりが、段落から記号と空白を除いた文字の集まりに等しい
#   (2) 各行の本文＋接続表現は、段落の中に順序どおりに現れる。つまり LLM は本文を切ってまとめるだけで、
#   語を足す・落とす・活用を変えることはできない。(3) 指示先は文書(段落の外を含む)のどこかに本文として現れる
import json
import re
import sys

from collections import Counter

from llint_sexpr import children, leaf, node, parse_all, pretty, to_string, words

# 主張の中身を持たない節(「〜からです」の「です」)。結論が前の文にあるので、指示語と同じ形 {です = 結論} で補わせる
COPULA = re.compile(r"(の|ん)?(です|だ|である|であり|でした|だった|だからです|(で|じゃ)(は)?(ありません|ない))")
IGNORED = re.compile(r"[\s、。，．,.「」『』（）()！？!?・：:；;`\"'*\-—…]")


def split():
    text = sys.stdin.read()
    for para in re.split(r"\n\s*\n", text):
        lines = [l for l in para.splitlines() if l.strip() and not re.match(r"\s*(#|-{3,}\s*$)", l)]
        p = re.sub(r"\*\*", "", " ".join(l.strip() for l in lines)).strip()
        if p:
            print(json.dumps(p, ensure_ascii=False))


def fail(msg):
    print(f"llint_text_tree: invalid table: {msg}", file=sys.stderr)
    sys.exit(1)


def body_tree(body, n, doc):
    """本文(語・括弧・指示語 {語 = 指示先})を PHRASE の木にする。括弧の対応はここで補修する。"""
    toks = re.findall(r"[(){}=]|[^\s(){}=]+", body)
    stack, dropped, i = [[]], 0, 0
    while i < len(toks):
        t = toks[i]
        i += 1
        if t == "{":
            j = i
            while j < len(toks) and toks[j] != "}":
                j += 1
            inner = [x for x in toks[i:j] if x not in "()"]
            i = j + 1
            if inner.count("=") != 1:
                fail(f"line {n}: a reference must be {{words = referent}}: {' '.join(toks[i - 1:j + 1])}")
            k = inner.index("=")
            src, ref = inner[:k], inner[k + 1:]
            if not src or not ref:
                fail(f"line {n}: empty side in a reference: {' '.join(inner)}")
            if IGNORED.sub("", "".join(ref)) not in doc:
                fail(f"line {n}: referent not found in the document: {''.join(ref)!r}")
            stack[-1].append(node("REF", [leaf(src[0]) if len(src) == 1 else node("PHRASE", map(leaf, src)),
                                          node("PHRASE", map(leaf, ref))]))
        elif t in ("}", "="):
            fail(f"line {n}: stray {t!r} outside a reference {{words = referent}}")
        elif t == "(":
            stack.append([])
        elif t == ")":
            if len(stack) == 1:
                dropped += 1
                continue
            kids = stack.pop()
            if kids:
                stack[-1].append(node("PHRASE", kids))
        else:
            stack[-1].append(leaf(t))
    closed = len(stack) - 1
    while len(stack) > 1:
        kids = stack.pop()
        if kids:
            stack[-1].append(node("PHRASE", kids))
    if dropped or closed:
        print(f"llint_text_tree: line {n}: repaired brackets (dropped {dropped} ')', closed {closed} '(')", file=sys.stderr)
    top = stack[0]
    # 本文全体が 1 つの括弧で囲まれていれば、それを節の木とする
    return top[0] if len(top) == 1 and top[0][0] == "PHRASE" else node("PHRASE", top)


def is_subsequence(part, whole):
    it = iter(whole)
    return all(ch in it for ch in part)


def build(para_path, doc_path):
    with open(para_path, encoding="utf-8") as f:
        want = IGNORED.sub("", f.read())
    with open(doc_path, encoding="utf-8") as f:
        doc = IGNORED.sub("", f.read())
    rows = [l for l in sys.stdin.read().splitlines() if l.strip() and not l.startswith("```")]
    parent, conn, tree, asserted, onarrow, order, got = {}, {}, {}, {}, {}, [], []
    # AND の id は先に集める(まとまりの節が AND の行より前に来てもよい)
    ands = {c[0].strip() for c in (l.rstrip().split("\t") for l in rows) if len(c) == 5 and c[4].strip() == "&"}
    for n, line in enumerate(rows, 1):
        cols = line.rstrip().split("\t")
        if len(cols) != 5:
            fail(f"line {n}: expected 5 tab-separated columns (id, parent, connective, assert, body): {line!r}")
        cid, par, c, deg, body = (x.strip() for x in cols)
        if cid == "skip":
            ws = re.findall(r"[^\s()]+", body)
            if re.search(r"ない|ません|なかった|ぬ$", "".join(ws)):
                fail(f"line {n}: a skip line must not hold a negation: {' '.join(ws)!r}. Dropping it turns a denial into a claim. "
                     "Keep the whole sentence 「〜のは、…からではありません」 as one main clause")
            got.append("".join(ws))
            print(f"llint_text_tree: skipped: {' '.join(ws)}", file=sys.stderr)
            continue
        if cid in parent or cid == "-":
            fail(f"line {n}: bad or duplicate clause id {cid}")
        if body == "&":
            if deg != "-" or par == "-":
                fail(f"line {n}: an AND line is <id> <parent> <connective> - & (it has a parent and no assert)")
            order.append(cid)
            parent[cid], conn[cid] = None, c
            if "->" in par:
                onarrow[cid] = tuple(x.strip() for x in par.split("->", 1))
            else:
                parent[cid] = par
                if c == "-":
                    fail(f"line {n}: an AND under a clause needs a connective (parent {par})")
            got.append(IGNORED.sub("", c if c != "-" else ""))
            continue
        try:
            degree = float(deg)
        except ValueError:
            degree = -1.0
        if not 0.0 <= degree <= 1.0:
            fail(f"line {n}: assert must be a number in [0, 1]: {deg!r}")
        t = body_tree(body, n, doc)
        if not children(t):
            fail(f"line {n}: clause {cid} has no words")
        if COPULA.fullmatch("".join(words(t))) and not any(k[0] == "REF" for k in children(t)):
            fail(f"line {n}: clause {cid} is only {''.join(words(t))!r} and claims nothing. If the sentence itself holds the conclusion "
                 "(〜のは、…からです), make that the main clause and put のは and です in a skip line. "
                 "If the conclusion is in an earlier sentence, write {です = the words of that conclusion}")
        tree[cid], asserted[cid] = t, deg
        if "->" in par:
            a, b = (x.strip() for x in par.split("->", 1))
            onarrow[cid], parent[cid] = (a, b), None
            conn[cid] = c
        else:
            parent[cid] = None if par == "-" else par
            if par in ands:
                pass  # AND のまとまりの節: 接続表現(て・し 等)は - でもよい
            elif (par == "-") != (c == "-"):
                fail(f"line {n}: a subordinate clause needs a connective, a main clause none (parent {par}, connective {c})")
            if c != "-" or par in ands:
                conn[cid] = c
        order.append(cid)
        text = IGNORED.sub("", "".join(words(t)) + (c if c != "-" else ""))
        if not is_subsequence(text, want):
            fail(f"line {n}: words not found in this order in the paragraph: {text[:30]!r}")
        got.append(text)
    if not order:
        fail("no clause")
    for a in ands:
        members = [m for m in order if parent.get(m) == a]
        if len(members) < 2:
            fail(f"AND {a} needs 2 or more clauses (lines whose parent is {a})")
        if any(m in ands for m in members):
            fail(f"AND {a}: a member cannot be another AND")
    for cid, (a, b) in onarrow.items():
        if a not in parent or parent[a] != b:
            fail(f"clause {cid}: arrow {a}->{b} does not exist (clause {a} must be subordinate to {b})")
    for cid in order:
        p, seen = parent[cid] if cid not in onarrow else onarrow[cid][0], {cid}
        if p is not None and p not in parent:
            fail(f"clause {cid}: unknown parent {p}")
        while p is not None:
            if p in seen:
                fail(f"clause {cid}: parent cycle")
            seen.add(p)
            p = parent[p] if p not in onarrow else onarrow[p][0]
    have = IGNORED.sub("", "".join(got))
    if Counter(have) != Counter(want):
        miss = "".join((Counter(want) - Counter(have)).elements())
        extra = "".join((Counter(have) - Counter(want)).elements())
        fail(f"words differ from the paragraph: missing {miss[:30]!r}, extra {extra[:30]!r}")

    def arrow(s):
        # 矢印 s → 親 を支える節は、矢印の SUB の中に入れ子にする
        inner = [arrow(t) for t in order if onarrow.get(t, (None,))[0] == s]
        return node("SUB", [leaf(conn[s]), conj(s) if s in ands else clause(s)] + inner)

    def conj(a):
        return node("AND", [node("ITEM", ([leaf(conn[m])] if conn[m] != "-" else []) + [clause(m)])
                            for m in order if parent[m] == a])

    def clause(cid):
        subs = [arrow(s) for s in order if parent[s] == cid]
        return node("CLAUSE", [node("ASSERT", [leaf(asserted[cid])]), tree[cid]] + subs)

    sys.stdout.write(to_string(node("DOC", [clause(c) for c in order if parent[c] is None and c not in onarrow])) + "\n")


def join():
    clauses = []
    for line in sys.stdin:
        if line.strip():
            clauses.extend(children(parse_all(line)[0]))
    sys.stdout.write(pretty(node("DOC", clauses)) + "\n")


if sys.argv[1] == "build":
    build(sys.argv[2], sys.argv[3])
else:
    {"split": split, "join": join}[sys.argv[1]]()
