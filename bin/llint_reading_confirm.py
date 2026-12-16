# 読み方の問い(stdin)を、はい・いいえ で答えられる質問にして端末に 1 つずつ出す。llint_reading_confirm.sh から呼ばれる。
# 階層化入力モデル: 選択フレーム(はい / いいえ / 分からない / 本文を見る / あとで)
#   指示語: 指す先の候補を 1 つずつ聞く。全部「いいえ」のときだけ入力フレーム(空行で省く)
#   たら: 順番を述べているか → 理由と結論を述べているか
#   接続の言葉が無い推論: A だから B と述べているか
#   A・B・C の関係: A だから B か → B だから A か → A だけで C か → B だけで C か。答えから読み方が決まる
# ヒトには本文が何を言っているかだけを聞き、論理の構造の名前は選ばせない。前に答えた所は問わない。
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone

from llint_reading import latest

log_path, by = sys.argv[1], sys.argv[2]
JST = timezone(timedelta(hours=9))
log = []
if os.path.exists(log_path):
    with open(log_path, encoding="utf-8") as f:
        log = [json.loads(l) for l in f if l.strip()]
done = set(latest(log, by)) | {tuple(e["key"]) for e in log if e["by"] == by and e["decision"] == "none"}
todo = [s for s in map(json.loads, filter(str.strip, sys.stdin)) if tuple(s["key"]) not in done]
print(f"llint_reading_confirm: {len(todo)} to ask", file=sys.stderr)
if not todo:
    sys.exit(0)
try:
    tty_in, tty_out = open("/dev/tty", encoding="utf-8"), open("/dev/tty", "w", encoding="utf-8")
except OSError:
    print("llint_reading_confirm: no terminal (/dev/tty) for the dialog\nNext: run it from an interactive terminal.", file=sys.stderr)
    sys.exit(2)


def ask(prompt):
    tty_out.write(prompt)
    tty_out.flush()
    line = tty_in.readline()
    if not line:
        raise EOFError
    return line.strip()


def choose(labels):
    tty_out.write("".join(f"  {n}  {t}\n" for n, t in enumerate(labels, 1)) + "  q  中断\n")
    while True:
        k = ask("番号 > ")
        if k == "q":
            raise KeyboardInterrupt
        if k.isascii() and k.isdigit() and 1 <= int(k) <= len(labels):
            return int(k) - 1


def record(s, decision, reading=None, asked=()):
    e = {"ts": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"), "by": by, "decision": decision, "key": s["key"],
         "reading": reading, "options": s["options"], "asked": list(asked)}
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")


class Later(Exception):
    pass


def yes(s, asked, question):
    """選択フレーム。はい = True、いいえ = False、分からない = None。あとで は Later。"""
    tty_out.write(f"\n{question}\n")
    while True:
        k = choose(["はい", "いいえ", "分からない・どちらとも言えない", "本文を見る", "あとで"])
        if k == 3:
            tty_out.write("\n" + "".join(f"  | {l}\n" for l in (s.get("source") or "（本文なし）").splitlines()) + f"\n{question}\n")
            continue
        if k == 4:
            raise Later
        asked.append({"question": question, "answer": ["はい", "いいえ", "分からない"][k]})
        return [True, False, None][k]


def read(s, asked):
    """質問を順に聞き、(decision, reading) を返す。"""
    if s["kind"] == "ref":
        random.shuffle(s["options"])
        got = []
        for o in s["options"]:
            got.append(yes(s, asked, f"{s['text']}は、「{o['label']}」のことですか？"))
            if got[-1]:
                return "choose", o["reading"]
        if None in got:
            return "defer", None
        t = ask("何のことですか（空行で省く）> ")
        return ("choose", t) if t else ("defer", None)
    p = s.get("plain") or s["key"][1:]
    if s["kind"] == "procedure":
        a, b = p
        first = yes(s, asked, f"本文は、「{a}」の次に「{b}」と、することの順番を述べていますか？")
        if first:
            return "choose", "procedure"
        second = yes(s, asked, f"本文は、「{a}」を理由にして「{b}」と述べていますか？")
        return ("choose", "inference") if second else ("defer" if None in (first, second) else "none", None)
    if s["kind"] == "link":
        r = yes(s, asked, f"本文は、「{p[0]}」だから「{p[1]}」と述べていますか？")
        return ("choose", "supports") if r else ("defer" if r is None else "none", None)
    a, b, c = p
    ab = yes(s, asked, f"本文は、「{a}」だから「{b}」と述べていますか？")
    if ab:
        return "choose", "chain_ab"
    ba = yes(s, asked, f"本文は、「{b}」だから「{a}」と述べていますか？")
    if ba:
        return "choose", "chain_ba"
    only_a = yes(s, asked, f"「{b}」でなくても、「{a}」だけで「{c}」と言えますか？")
    only_b = yes(s, asked, f"「{a}」でなくても、「{b}」だけで「{c}」と言えますか？")
    if None in (ab, ba, only_a, only_b):
        return "defer", None
    if only_a != only_b:
        return "none", None  # 片方だけで足りる、という読み方は、いまの形では表せない
    return "choose", "parallel" if only_a else "and"


try:
    for n, s in enumerate(todo, 1):
        asked = []
        tty_out.write(f"\n[{n}/{len(todo)}]")
        try:
            decision, reading = read(s, asked)
        except Later:
            decision, reading = "defer", None
        record(s, decision, reading, asked)
except (KeyboardInterrupt, EOFError):
    print("llint_reading_confirm: interrupted. The answers so far are in the log. Next: rerun when ready.", file=sys.stderr)
    sys.exit(1)
print("llint_reading_confirm: all asked. Next: llint_reading_apply.sh", file=sys.stderr)
