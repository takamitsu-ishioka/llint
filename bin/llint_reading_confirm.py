# 読み方の問い(stdin)を端末に 1 つずつ出し、ヒトに選ばせる。llint_reading_confirm.sh から呼ばれる。
# 階層化入力モデル: 選択フレーム(読み方 / どれでもない / あとで) → 指示語の「どれでもない」だけ入力フレーム(空行で戻る)
# 選択肢の並び順は混ぜる。前に選んだ所は問わない。
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone

from llint_reading import latest

log_path, by = sys.argv[1], sys.argv[2]
JST = timezone(timedelta(hours=9))
ASK = {"procedure": "この「たら」は、どちらの意味ですか。", "structure": "A と B は、C をどう支えていますか。", "ref": "何を指していますか。"}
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


def record(s, decision, reading=None):
    e = {"ts": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"), "by": by, "decision": decision, "key": s["key"],
         "reading": reading, "options": s["options"]}
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")


try:
    for n, s in enumerate(todo, 1):
        random.shuffle(s["options"])
        while True:
            src = "".join(f"  | {l}\n" for l in (s.get("source") or "（本文なし）").splitlines())
            tty_out.write(f"\n[{n}/{len(todo)}] 本文:\n{src}\n{s['text']}\n  {ASK[s['kind']]}\n\n")
            k = choose([o["label"] for o in s["options"]] + ["どれでもない", "あとで"]) - len(s["options"])
            if k < 0:
                record(s, "choose", s["options"][k]["reading"])
            elif k == 1:
                record(s, "defer")
            elif s["kind"] == "ref":
                t = ask("指しているもの（空行で戻る）> ")
                if not t:
                    continue
                record(s, "choose", t)
            else:
                record(s, "none")
            break
except (KeyboardInterrupt, EOFError):
    print("llint_reading_confirm: interrupted. The choices so far are in the log. Next: rerun when ready.", file=sys.stderr)
    sys.exit(1)
print("llint_reading_confirm: all asked. Next: llint_reading_apply.sh", file=sys.stderr)
