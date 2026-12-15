# 命題グラフの候補(stdin)を人間が 1 件ずつ確認し、確定した分だけを stdout に出す。
# llint_proposition_edit.sh から呼ばれる。対話は端末(/dev/tty)で行うので、パイプは汚れない。
# 階層化入力モデル: 選択フレーム(a/r/e/q)→ e で入力フレーム(新しい文言)。
#   入力フレームで空行 = キャンセル(選択フレームへ 1 段戻る)。最上位の q = 全体の中断。
# 命題グラフは、子がすべて残ったものだけを出す(doc は残った子だけで作り直す)。
# exit code: 0 = 確定して出力した、1 = 中断した(何も出力しない)、2 = 入力の誤り。
import sys

from llint_records import RecordError, dump, parse_lines


def ask(tty_in, tty_out, prompt):
    tty_out.write(prompt)
    tty_out.flush()
    line = tty_in.readline()
    if not line:
        raise EOFError
    return line.rstrip("\n")


def main():
    try:
        meta, props, graphs = parse_lines(sys.stdin, "stdin")
    except RecordError as ex:
        print(f"llint_proposition_edit: {ex}", file=sys.stderr)
        print("Next: fix the input, then rerun.", file=sys.stderr)
        sys.exit(2)
    if not props:
        print("llint_proposition_edit: no propositions on stdin", file=sys.stderr)
        print("Next: pipe the output of llint_text_parse.sh into this command.", file=sys.stderr)
        sys.exit(2)
    try:
        tty_in, tty_out = open("/dev/tty", encoding="utf-8"), open("/dev/tty", "w", encoding="utf-8")
    except OSError:
        print("llint_proposition_edit: no terminal (/dev/tty) for the dialog", file=sys.stderr)
        print("Next: run it from an interactive terminal.", file=sys.stderr)
        sys.exit(2)

    kept = {}
    items = list(props.values())
    try:
        for n, p in enumerate(items, 1):
            outgoing = [f"  {g['id']} {g['type']} {' '.join(g['members'])}" for g in graphs.values()
                        if g["type"] != "doc" and p["id"] in g["members"]]
            tty_out.write(f"\n[{n}/{len(items)}] {p['id']} (conf {p['conf']}): {p['text']}\n")
            for o in outgoing:
                tty_out.write(o + "\n")
            while True:
                c = ask(tty_in, tty_out, "a=採用 r=棄却 e=文言を直して採用 q=中断 > ").strip()
                if c == "a":
                    kept[p["id"]] = p
                    break
                if c == "r":
                    break
                if c == "e":
                    t = ask(tty_in, tty_out, "新しい文言（空行で戻る）> ").strip()
                    if t:
                        # 木と 5W1H は直す前の文のもの。残すと検査が古い文で行われるので捨てる
                        kept[p["id"]] = {k: v for k, v in p.items() if k not in ("tree", "w5h1")} | {"text": t}
                        break
                    continue
                if c == "q":
                    raise KeyboardInterrupt
    except (KeyboardInterrupt, EOFError):
        print("llint_proposition_edit: interrupted; nothing written", file=sys.stderr)
        print("Next: rerun when ready.", file=sys.stderr)
        sys.exit(1)

    # 命題グラフを子に持つ命題グラフもあるので、子がすべて残るものを子から順に(再帰的に)決める
    memo = {}

    def keeps(i):
        if i in props:
            return i in kept
        if i not in memo:
            memo[i] = all(keeps(m) for m in graphs[i]["members"])
        return memo[i]
    kept_graphs = {i: g for i, g in graphs.items() if g["type"] != "doc" and keeps(i)}
    for i, g in graphs.items():
        if g["type"] == "doc":
            inner = {m for k in kept_graphs.values() for m in k["members"]}
            kept_graphs[i] = {**g, "members": [x for x in list(kept) + list(kept_graphs) if x not in inner]}
    dump(None, kept, kept_graphs)
    print(f"llint_proposition_edit: kept {len(kept)}/{len(props)} proposition(s), "
          f"{len(kept_graphs)}/{len(graphs)} graph(s)", file=sys.stderr)
    print("Next: append to a world model, or check with llint_document_check.sh.", file=sys.stderr)


main()
