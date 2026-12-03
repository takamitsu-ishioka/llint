# 命題グラフの候補(stdin)を人間が 1 件ずつ確認し、確定した分だけを stdout に出す。
# llint_proposition_edit.sh から呼ばれる。対話は端末(/dev/tty)で行うので、パイプは汚れない。
# 階層化入力モデル: 選択フレーム(a/r/e/q)→ e で入力フレーム(新しい文言)。
#   入力フレームで空行 = キャンセル(選択フレームへ 1 段戻る)。最上位の q = 全体の中断。
# 関係は、両端の命題がどちらも採用されたものだけを出す。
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
        meta, props, rels = parse_lines(sys.stdin, "stdin")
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
            outgoing = [f"  {r['type']} → {r['to']}: {props[r['to']]['text'] if r['to'] in props else '（矢印）'}"
                        for r in rels if r["from"] == p["id"]]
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
                        kept[p["id"]] = {**p, "text": t}
                        break
                    continue
                if c == "q":
                    raise KeyboardInterrupt
    except (KeyboardInterrupt, EOFError):
        print("llint_proposition_edit: interrupted; nothing written", file=sys.stderr)
        print("Next: rerun when ready.", file=sys.stderr)
        sys.exit(1)

    # 関係を指す関係もあるので、両端が残るものを増えなくなるまで集める
    kept_ids, kept_rels = set(kept), []
    while True:
        more = [r for r in rels if r not in kept_rels and r["from"] in kept_ids and r["to"] in kept_ids]
        if not more:
            break
        kept_rels.extend(more)
        kept_ids.update(r["id"] for r in more if r.get("id"))
    kept_rels = [r for r in rels if r in kept_rels]
    dump(None, kept, kept_rels)
    print(f"llint_proposition_edit: kept {len(kept)}/{len(props)} proposition(s), "
          f"{len(kept_rels)}/{len(rels)} relation(s)", file=sys.stderr)
    print("Next: append to a world model, or check with llint_document_check.sh.", file=sys.stderr)


main()
