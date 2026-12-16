# 通っていない推論(stdin のふるい済みの候補)を 1 つずつ端末に出し、足りない前提をヒトに選ばせる。llint_premise_confirm.sh から呼ばれる。
# 階層化入力モデル:
#   選択フレーム(候補 / どれでもない / あとで)
#     → 候補: 選択フレーム(この文のまま認める / 言い回しを直した候補を出させる / 戻る)
#     → どれでもない: 選択フレーム(理由を伝えて別の候補 / 前提の文を自分で書く / この推論は認めない / 戻る)
#       → 自分で書く: 入力フレーム(空行で戻る) → 導けないときだけ選択フレーム(書き直す / 文は正しく、結論の方が誤り / それでも署名する)
#         文は正しく、結論の方が誤り = 文を前提として署名し(accept)、この推論は認めない(reject_inference)。2 つの記録を残す
# 前提を 1 つ認めたら止まる(終了コード 3)。ほかの推論も通るかもしれないので、問い直してから続ける。
# ログの decision: accept = 前提を認めた、none = 見せた候補はどれでもない、reject_inference = 推論を認めない、defer = あとで。
#   (reject は、1 件ずつ はい・いいえ で聞いていた版の「この前提を認めない」)
#   options に、見せた候補を見せた順に残す。選ばれなかっただけの候補は、認めなかったことにはしない。
import json
import os
import random
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from llint_premise_log import current, retracted

log_path, by, session, model_a, model_b, times, tally_path, cache_path = sys.argv[1:9]
BIN = os.path.dirname(os.path.abspath(__file__))
JST = timezone(timedelta(hours=9))


def read_jsonl(lines):
    return [json.loads(l) for l in lines if l.strip()]


def norm(t):
    return t.strip().rstrip("。")


def candidates(rows):
    """ふるいの答えを候補ごとにまとめ、足せば導けるものだけを返す。2 つ目の値は、見せない候補の数。"""
    cands = {}
    for r in rows:
        c = r["candidate"]
        e = cands.setdefault((c["id"], norm(c["premise"])), {**c, "x": r["x"], "y": r["y"]})
        e[r["test"]] = r["answer"] == "導ける"
    good = [c for c in cands.values() if c.get("with")]
    return good, len(cands) - len(good)


log = []
if os.path.exists(log_path):
    with open(log_path, encoding="utf-8") as f:
        log = read_jsonl(f)
with open(tally_path, encoding="utf-8") as f:
    tally = {r["id"]: r for r in read_jsonl(f)}  # 同じ推論は、最後の集計を使う
accepted = list(current(log, by))
gone = retracted(log, by)  # 取り消した前提は、どの推論の候補にも出さない


def turned_down(x, y):
    """この推論について、ヒトがもう退けた候補。"""
    out = {norm(p) for p in gone}
    for e in log:
        if (e["x"], e["y"]) == (x, y):
            if e["decision"] == "none":
                out |= {norm(o["premise"]) for o in e["options"]}
            elif e["decision"] == "reject":
                out.add(norm(e["proposed"]))
    return out


def closed(x, y):
    return any((e["x"], e["y"]) == (x, y) and (e["decision"] == "reject_inference" or e["decision"] == "defer" and e["session"] == session)
               for e in log)


good, hidden = candidates(read_jsonl(sys.stdin))
todo = {}  # 推論の id → 候補
for c in good:
    if not closed(c["x"], c["y"]) and norm(c["premise"]) not in turned_down(c["x"], c["y"]) | {norm(p) for p in accepted}:
        todo.setdefault(c["id"], []).append(c)
print(f"llint_premise_confirm: {len(todo)} inference(s) to ask; {hidden} candidate(s) hidden (not confirmed that adding the premise makes the conclusion follow)", file=sys.stderr)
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


def choose(labels):
    """選択フレーム。選んだ番号(0 始まり)を返す。q で中断。"""
    say("".join(f"  {n}  {t}\n" for n, t in enumerate(labels, 1)) + "  q  中断\n")
    while True:
        k = ask("番号 > ")
        if k == "q":
            raise KeyboardInterrupt
        if k.isascii() and k.isdigit() and 1 <= int(k) <= len(labels):
            return int(k) - 1


def record(inf, decision, options, chosen=None, written=None, reason=None):
    e = {"ts": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"), "session": session, "by": by, "decision": decision,
         "premise": written or (chosen and chosen["premise"]), "proposed": chosen and chosen["premise"],
         "proposer": chosen and chosen["proposer"], "x": inf["x"], "y": inf["y"],
         **({"reason": reason} if reason else {}),
         "options": [{"premise": o["premise"], "proposer": o["proposer"], "alone": o.get("alone")} for o in options]}
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")
    log.append(e)


def tool(name, args, rows):
    p = subprocess.run([os.path.join(BIN, name), *args], capture_output=True, text=True,
                       input="".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return read_jsonl(p.stdout.splitlines())


def question(c):
    ps = c["premises"] + [{"id": f"H{n}", "text": t} for n, t in enumerate(accepted, 1)
                          if norm(t) not in {norm(p["text"]) for p in c["premises"]}]
    return {"id": c["id"], "premises": ps, "x": c["x"], "y": c["y"], "source": c.get("source")}


def more(c, shown):
    """別の候補を LLM 2 つに出させ、ふるいにかける。"""
    say("別の候補を出させています...\n")
    q = {**question(c), "avoid": sorted(turned_down(c["x"], c["y"]) | shown),
         "reasons": sorted({r for r in gone.values() if r} | {e["reason"] for e in log if e.get("reason") and (e["x"], e["y"]) == (c["x"], c["y"])})}
    answers = tool("llint_derivation_ask.sh", [model_a, "1"], [q]) + tool("llint_derivation_ask.sh", [model_b, "1"], [q])
    return [o for o in candidates(tool("llint_premise_screen.sh", [cache_path, model_a, model_b, "2", "2"], answers))[0] if norm(o["premise"]) not in shown]


def write(c):
    """入力フレーム。認める文と、その文が結論を崩すとヒトが見たかを返す。文が None なら 1 段戻る。"""
    while True:
        t = ask("前提の文（空行で戻る）> ")
        if not t:
            return None, False
        say("確かめています...\n")
        q = question(c)
        qs = tool("llint_derivation_repeat.sh", [times], [{**q, "premises": q["premises"] + [{"id": "M", "text": t}]}])
        yes = sum(a["answer"] == "導ける" for m in (model_a, model_b) for a in tool("llint_derivation_ask_cached.sh", [cache_path, m, times], qs))
        if yes == 2 * int(times):
            return t, False
        say(f"この文を足しても、導けると答えたのは {2 * int(times)} 回中 {yes} 回です。\n")
        say("署名すると、この文は一般に成り立つ前提として世界モデルに入ります。\n")
        k = choose(["書き直す", f"「{t}」は正しい。誤っているのは結論の方（この文を前提として署名し、この推論は認めない）",
                    f"「{t}」を前提として署名する（この推論は、まだ決めない）"])
        if k:
            return t, k == 1


def rephrase(c):
    """候補の言い回しを LLM 2 つに直させる。足せば導けるものだけを、元の候補と並べて返す。"""
    why = ask("気になる言い回し（空行で省く）> ")
    say("言い換えを出させています...\n")
    answers = []
    for m in (model_a, model_b):
        p = subprocess.run([os.path.join(BIN, "llint_premise_rephrase.sh"), m, why], capture_output=True, text=True, input=c["premise"])
        answers += [{**question(c), "model": m, "answer": "足りない", "missing": t} for t in p.stdout.splitlines()]
    return [o for o in candidates(tool("llint_premise_screen.sh", [cache_path, model_a, model_b, "2", "2"], answers))[0]
            if norm(o["premise"]) != norm(c["premise"])]


def done():
    print("llint_premise_confirm: accepted one. Next: ask the remaining inferences again with it.", file=sys.stderr)
    sys.exit(3)


def ask_inference(head, options):
    c, shown = options[0], set()
    while True:
        random.shuffle(options)
        shown |= {norm(o["premise"]) for o in options}
        while True:
            say(head)
            labels = [o["premise"] + ("\n     （元の前提を使わず、この文だけで結論が出る。推論の言い直しかもしれない）" if o.get("alone")
                                      else "\n     （推論の言い直しでないかは、確かめられなかった）" if "alone" not in o else "") for o in options]
            k = choose(labels + ["どれでもない", "あとで"])
            if k < len(options):
                o = options[k]
                say(f"\n「{o['premise']}」（この案を出したのは {o['proposer']}）\n")
                k = choose(["この文のまま、前提として署名する", "言い回しを直した候補を出させる", "戻る"])
                if k == 0:
                    record(c, "accept", options, o)
                    done()
                if k == 1:
                    new = rephrase(o)
                    if new:
                        options = new + [o]
                        break
                    say("使える言い換えは出ませんでした。\n")
                continue
            if k == len(options) + 1:
                record(c, "defer", options)
                return
            say("\nどれでもないときは:\n")
            k = choose(["理由を伝えて、別の候補を出させる", "前提の文を自分で書く", "この推論は認めない", "戻る"])
            if k == 0:
                record(c, "none", options, reason=ask("違う理由（書くと、次の候補に生かす。空行で省く）> "))
                new = more(c, shown)
                if new:
                    options = new
                    break
                say("別の候補は出ませんでした。\n")
            elif k == 1:
                t, refutes = write(c)
                if t:
                    record(c, "accept", options, written=t)
                    if refutes:
                        record(c, "reject_inference", options, reason=t)
                    done()
            elif k == 2:
                record(c, "reject_inference", options, reason=ask("認めない理由（空行で省く）> "))
                return


if accepted:
    say("\nいま認めている前提（この判定に使っています。取り消すには q で中断して llint_premise_retract.sh）:\n" + "".join(f"  - {p}\n" for p in accepted))
try:
    for n, (i, options) in enumerate(todo.items(), 1):
        t = tally[i]
        lack = f"、{t['total'] - t['answered']} 回は答えなし" if t["answered"] < t["total"] else ""
        ask_inference(f"\n[{n}/{len(todo)}] 本文:\n  | {options[0].get('source') or '（本文なし）'}\n\n{options[0]['x']}\n   → {options[0]['y']}\n"
                      f"  いまの前提だけで導けると答えたのは、{t['total']} 回中 {t['yes']} 回{lack}。\n"
                      "  足りない前提はどれですか。選ぶと、一般に成り立つ前提として署名したことになります。\n\n", options)
except (KeyboardInterrupt, EOFError):
    print("llint_premise_confirm: interrupted. The decisions so far are in the log. Next: rerun when ready.", file=sys.stderr)
    sys.exit(1)
print("llint_premise_confirm: all asked.", file=sys.stderr)
