# 足りない前提の候補(stdin)を端末でヒトに 1 件ずつ問い、判断をログに 1 行ずつ追記する。llint_premise_confirm.sh から呼ばれる。
# 階層化入力モデル: 選択フレーム(a/e/r/s/q) → e で入力フレーム(新しい文。空行で 1 段戻る)
#   → 直した文で導けないときだけ、選択フレーム(k=それでも認める / b=戻る)
# 1 件認めたら止まる(終了コード 3)。認めた前提でほかの推論も通るかもしれないので、問い直してから続ける。
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

log_path, by, session, model = sys.argv[1:5]
JST = timezone(timedelta(hours=9))


def read_jsonl(lines):
    return [json.loads(l) for l in lines if l.strip()]


cands = {}
for r in read_jsonl(sys.stdin):
    c = cands.setdefault((r["candidate"]["id"], r["candidate"]["premise"]), {**r["candidate"], "x": r["x"], "y": r["y"]})
    c[r["test"]] = r["answer"] == "導ける"
log = []
if os.path.exists(log_path):
    with open(log_path, encoding="utf-8") as f:
        log = read_jsonl(f)
decided = {(e["x"], e["y"], e["proposed"]) for e in log if e["decision"] != "defer" or e["session"] == session}
useless = [c for c in cands.values() if c.get("with") is False]
unchecked = [c for c in cands.values() if "with" not in c]
todo = [c for c in cands.values() if c.get("with") and (c["x"], c["y"], c["premise"]) not in decided]
todo.sort(key=lambda c: bool(c.get("alone")))  # この文だけで導けるものは後ろへ
print(f"llint_premise_confirm: {len(todo)} to ask, {len(useless)} hidden (adding the premise does not make the conclusion follow), {len(unchecked)} not checked (no valid answer)", file=sys.stderr)
if not todo:
    sys.exit(0)
try:
    tty_in, tty_out = open("/dev/tty", encoding="utf-8"), open("/dev/tty", "w", encoding="utf-8")
except OSError:
    print("llint_premise_confirm: no terminal (/dev/tty) for the dialog", file=sys.stderr)
    print("Next: run it from an interactive terminal.", file=sys.stderr)
    sys.exit(2)


def say(s):
    tty_out.write(s)
    tty_out.flush()


def ask(prompt):
    say(prompt)
    line = tty_in.readline()
    if not line:
        raise EOFError
    return line.strip()


def record(c, decision, premise):
    e = {"ts": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"), "session": session, "by": by, "decision": decision,
         "premise": premise, "proposed": c["premise"], "proposer": c["proposer"], "x": c["x"], "y": c["y"]}
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")


def follows(c, text):
    """直した文を足せば導けるか。答えが得られなければ None。"""
    say("確かめています...\n")
    ps = c["premises"] + [{"id": f"H{n}", "text": e["premise"]} for n, e in enumerate(log, 1) if e["decision"] == "accept"]
    q = {"id": "edited", "premises": ps + [{"id": "M", "text": text}], "x": c["x"], "y": c["y"]}
    p = subprocess.run([os.path.join(os.path.dirname(os.path.abspath(__file__)), "llint_derivation_ask.sh"), model, "1"],
                       input=json.dumps(q, ensure_ascii=False) + "\n", capture_output=True, text=True)
    return json.loads(p.stdout)["answer"] == "導ける" if p.returncode == 0 else None


def edited(c):
    """入力フレーム。認める文を返す。None なら 1 段戻る。"""
    while True:
        t = ask("新しい文（空行で戻る）> ")
        if not t:
            return None
        ok = follows(c, t)
        if ok:
            return t
        say("この文を足しても、まだ導けません。\n" if ok is False else "確かめられませんでした（LLM の答えが得られない）。\n")
        while True:
            k = ask("k=それでも認める  b=文を直す > ")
            if k == "k":
                return t
            if k == "b":
                break


try:
    for n, c in enumerate(todo, 1):
        say(f"\n[{n}/{len(todo)}] {c['x']}\n   → {c['y']}\n"
            f"  いまの前提だけでは導けません。次を認めれば導けます（提案: {c['proposer']}）:\n\n    {c['premise']}\n\n")
        if c.get("alone"):
            say("  注意: 元の前提を使わず、この文だけで導けます。推論を言い直しただけなら、認めると結論を前提に入れることになります。\n")
        elif "alone" not in c:
            say("  注意: この文だけで導けてしまうか（推論の言い直しでないか）は、確かめられませんでした。\n")
        if c.get("split"):
            say("  注意: いまの前提で導けるかは、LLM 2 つの答えが割れています。この前提は要らないかもしれません。\n")
        while True:
            k = ask("a=認める  e=直して認める  r=認めない  s=保留  q=中断 > ")
            if k in ("a", "e"):
                t = c["premise"] if k == "a" else edited(c)
                if t is None:
                    continue
                record(c, "accept", t)
                print("llint_premise_confirm: accepted one. Next: ask the remaining inferences again with it.", file=sys.stderr)
                sys.exit(3)
            if k in ("r", "s"):
                record(c, "reject" if k == "r" else "defer", c["premise"])
                break
            if k == "q":
                raise KeyboardInterrupt
except (KeyboardInterrupt, EOFError):
    print("llint_premise_confirm: interrupted. The decisions so far are in the log. Next: rerun when ready.", file=sys.stderr)
    sys.exit(1)
print("llint_premise_confirm: all asked.", file=sys.stderr)
