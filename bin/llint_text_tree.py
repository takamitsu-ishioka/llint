# llint_text_tree.sh の下請け。モードは第 1 引数で選ぶ(どれも stdin → stdout)。
#   split:              文書を段落に分け、1 行 1 段落の JSON 文字列で出す。見出し(#)・区切り線(---)は主張ではないので捨て、
#                       強調の ** は外す
#   build <段落ファイル>: LLM が返した表(下記)を検査し、正しければ (doc ...) の S 式 1 行にする。誤りは stderr に出して終了コード 1
#   join:               1 行 1 個の (doc ...) を、文書順に 1 つの (doc ...) にまとめる
# 役割の分け方: 判断(語の切り方・どの句か・どの節がどの節に係るか)は LLM、手順(括弧を組む・検査する)は Python。
# LLM に S 式を書かせると、長い文書で括弧の数を誤る。表なら括弧が無いので、数え間違いが起きない。
# 表の文法(タブ区切り、1 行 1 件、本文の順に並べる):
#   clause <節id> <親の節id か ->          節を宣言する。親が - なら主節
#   phrase <節id> <ラベル> <語 語 ...>     句。ラベルは NP PP VP ADJP ADVP
#   conn   <節id> <接続表現>               従属節を親につなぐ語(れば・ので 等)。従属節にちょうど 1 つ
#   skip   <語 語 ...>                     どの命題にも入れない語(談話標識・分裂文の「〜なのは」等)。捨てたことが表に残る
# 検査(決定的): 句の語と接続表現を表の順につなぐと、段落から記号と空白を除いた文字列と一致すること。
#   つまり LLM は本文を切って分類するだけで、語を足す・落とす・活用を変えることはできない
import json
import re
import sys

from llint_sexpr import children, parse_all, to_string

LABELS = {"NP", "PP", "VP", "ADJP", "ADVP"}
# 照合で無視する文字(句読点・括弧・引用符・記号・空白)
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


def build(para_path):
    with open(para_path, encoding="utf-8") as f:
        para = f.read()
    rows = [l for l in sys.stdin.read().splitlines() if l.strip() and not l.startswith("```")]
    parent, conn, phrases, order, stream = {}, {}, {}, [], []
    for n, line in enumerate(rows, 1):
        cols = line.split("\t")
        kind = cols[0].strip()
        if kind == "clause" and len(cols) == 3:
            cid, par = cols[1].strip(), cols[2].strip()
            if cid in parent:
                fail(f"line {n}: clause {cid} declared twice")
            parent[cid], phrases[cid] = (None if par == "-" else par), []
            order.append(cid)
        elif kind == "phrase" and len(cols) == 4:
            cid, lab, ws = cols[1].strip(), cols[2].strip(), cols[3].split()
            if cid not in parent:
                fail(f"line {n}: phrase of undeclared clause {cid}")
            if lab not in LABELS or not ws:
                fail(f"line {n}: bad label or empty phrase: {line!r}")
            phrases[cid].append([lab] + ws)
            stream.extend(ws)
        elif kind == "conn" and len(cols) == 3:
            cid, c = cols[1].strip(), cols[2].strip()
            if cid not in parent or cid in conn or not c:
                fail(f"line {n}: conn of undeclared clause, second conn, or empty: {line!r}")
            conn[cid] = c
            stream.append(c)
        elif kind == "skip" and len(cols) == 2:
            ws = cols[1].split()
            stream.extend(ws)
            if ws:
                print(f"llint_text_tree: skipped: {' '.join(ws)}", file=sys.stderr)
        else:
            fail(f"line {n}: expected clause/phrase/conn/skip with the right number of tab-separated columns: {line!r}")
    if not order:
        fail("no clause")
    for cid in order:
        p = parent[cid]
        if p is not None and p not in parent:
            fail(f"clause {cid}: unknown parent {p}")
        if (p is None) != (cid not in conn):
            fail(f"clause {cid}: a subordinate clause needs exactly one conn, a main clause none")
        if not phrases[cid]:
            fail(f"clause {cid}: no phrase")
        seen = {cid}
        while p is not None:
            if p in seen:
                fail(f"clause {cid}: parent cycle")
            seen.add(p)
            p = parent[p]
    want, got = IGNORED.sub("", para), IGNORED.sub("", "".join(stream))
    if want != got:
        i = next((k for k in range(min(len(want), len(got))) if want[k] != got[k]), min(len(want), len(got)))
        fail(f"words differ from the paragraph at char {i}: paragraph {want[i:i + 15]!r}, table {got[i:i + 15]!r}")

    def clause(cid):
        subs = [["sub", conn[s], clause(s)] for s in order if parent[s] == cid]
        return ["clause", ["S"] + phrases[cid]] + subs

    sys.stdout.write(to_string(["doc"] + [clause(c) for c in order if parent[c] is None]) + "\n")


def join():
    clauses = []
    for line in sys.stdin:
        if line.strip():
            clauses.extend(children(parse_all(line)[0]))
    sys.stdout.write(to_string(["doc"] + clauses) + "\n")


if sys.argv[1] == "build":
    build(sys.argv[2])
else:
    {"split": split, "join": join}[sys.argv[1]]()
