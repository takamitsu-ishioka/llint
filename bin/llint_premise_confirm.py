# 通っていない推論(stdin のふるい済みの候補)の足りない前提を、はい・いいえ で答えられる質問にしてヒトに聞く。llint_premise_confirm.sh から呼ばれる。
# 前提の文や「一般に成り立つか」は判断させない。候補を、経験で答えられる質問(反例があるか)に直してから聞く。
# 階層化入力モデル:
#   選択フレーム(はい / いいえ / 分からない / 元の文章を見る / あとで)
#     → いいえ: 質問を打ち消した文(答えたとおりの文)を前提として記録する
#     → はい: 選択フレーム(具体例 / ほかのことを書く / 具体例は言わない) → 選んだ事実を前提として記録する
#         → 選択フレーム(それなら、文章の結論は言いすぎか: はい / いいえ / 弱めて書けば言える / 分からない)
#             → 弱めて書けば言える: 選択フレーム(書き方の案 / 自分で書く / 戻る)
#   記録する直前に、前の答えと食い違わないかを LLM 2 つに確かめさせ、食い違いそうなら:
#     選択フレーム(同時に成り立つか: はい / いいえ / 分からない) → いいえ: 選択フレーム(前の答えを取り消すか: はい / いいえ = 今の答えを記録しない)
# 前提を 1 つ記録したら止まる(終了コード 3)。ほかの推論の答えも変わりうるので、問い直してから続ける。
# ログの decision: accept = 前提を認めた、none = 候補は崩れた(はい)、unknown = 分からない、reject_inference = 推論を認めない(rewrite があれば、弱めて書き直す)、
#   verdict = 事実があっても結論はこのまま(keep)か分からない(unknown)、defer = あとで。
#   question と answer に、聞いた質問と答えを残す。
import json
import os
import random
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from llint_premise_log import current, retracted
from llint_terminal import open_terminal

log_path, by, session, model_a, model_b, cache_path = sys.argv[1:7]
BIN = os.path.dirname(os.path.abspath(__file__))
JST = timezone(timedelta(hours=9))


def read_jsonl(lines):
    return [json.loads(l) for l in lines if l.strip()]


def norm(t):
    return t.strip().rstrip("。")


def candidates(rows):
    """ふるいの答えを候補ごとにまとめ、足せば導けるものを返す。2 つ目の値は、使わない候補の数。
    1 つも無い推論は、ふるいに落ちた候補を使う。記録するのは質問への答えだけなので、候補が完全でなくても害は無い。"""
    cands = {}
    for r in rows:
        c = r["candidate"]
        e = cands.setdefault((c["id"], norm(c["premise"])), {**c, "x": r["x"], "y": r["y"]})
        e[r["test"]] = r["answer"] == "導ける"
    good = [c for c in cands.values() if c.get("with")]
    have = {c["id"] for c in good}
    good += [c for c in cands.values() if c["id"] not in have]
    return good, len(cands) - len(good)


log = []
if os.path.exists(log_path):
    with open(log_path, encoding="utf-8") as f:
        log = read_jsonl(f)
made_path = os.path.join(os.path.dirname(cache_path) or ".", "questions.jsonl")  # 作った質問の控え(二次情報)
accepted = list(current(log, by))
gone = retracted(log, by)  # 取り消した前提は、どの推論の候補にも出さない


def turned_down(x, y):
    """この推論について、ヒトがもう退けた候補。"""
    out = {norm(p) for p in gone}
    for e in log:
        if (e["x"], e["y"]) == (x, y):
            if e["decision"] == "none" or e.get("question"):  # 一度聞いたことは、答えが何でも聞き直さない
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
print(f"llint_premise_confirm: {len(todo)} inference(s) to ask; {hidden} weaker candidate(s) not used", file=sys.stderr)
if not todo:
    sys.exit(0)
try:
    say, ask = open_terminal()
except OSError:
    print("llint_premise_confirm: no terminal (/dev/tty) for the dialog", file=sys.stderr)
    print("Next: run it from an interactive terminal.", file=sys.stderr)
    sys.exit(2)


comments = []


def choose(labels):
    """選択フレーム。選んだ番号(0 始まり)を返す。q で中断。番号の後ろに書いた言葉は、次の記録に comment として残す。"""
    say("".join(f"  {n}  {t}\n" for n, t in enumerate(labels, 1)) + "  q  中断\n")
    while True:
        k = ask("番号 > ")
        if k == "q":
            raise KeyboardInterrupt
        m = re.fullmatch(r"([0-9]+)(?:[\s　]+|(?=[(（]))?(.*)", k)
        if m and 1 <= int(m[1]) <= len(labels) and (not m[2] or not m[2][0].isdigit()):
            if m[2]:
                comments.append(m[2].strip("()（） "))
            return int(m[1]) - 1
        say(f"1 から {len(labels)} の番号か q を打ってください。番号の後ろに、空白を空けて言葉を添えてもかまいません。\n")


def record(inf, decision, options, chosen=None, written=None, reason=None, asked=None, **extra):
    e = {"ts": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"), "session": session, "by": by, "decision": decision,
         "premise": written or (chosen and chosen["premise"]), "proposed": chosen and chosen["premise"],
         "proposer": chosen and chosen["proposer"], "x": inf["x"], "y": inf["y"],
         **({"reason": reason} if reason else {}), **(asked or {}), **extra, **({"comment": " / ".join(comments)} if comments else {}),
         "options": [{"premise": o["premise"], "proposer": o["proposer"], "alone": o.get("alone")} for o in options]}
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")
    log.append(e)
    comments.clear()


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
    say("ほかの質問を考えています...\n")
    q = {**question(c), "avoid": sorted(turned_down(c["x"], c["y"]) | shown),
         "reasons": sorted({r for r in gone.values() if r} | {e["reason"] for e in log if e.get("reason") and (e["x"], e["y"]) == (c["x"], c["y"])})}
    answers = tool("llint_derivation_ask.sh", [model_a, "1"], [q]) + tool("llint_derivation_ask.sh", [model_b, "1"], [q])
    return [o for o in candidates(tool("llint_premise_screen.sh", [cache_path, model_a, model_b, "2", "2"], answers))[0] if norm(o["premise"]) not in shown]


def to_question(c):
    """候補を質問に直す。もう答えの分かっていることなら None。
    いいえ の文だけで推論が導けるとは限らない。記録するのは答えたとおりの文で、足りるかどうかは後の問い直しで分かる。"""
    key = {"premise": c["premise"], "x": c["x"], "y": c["y"], "source": c.get("source"), "known": accepted}
    made = []
    if os.path.exists(made_path):
        with open(made_path, encoding="utf-8") as f:
            made = read_jsonl(f)
    for m in made:
        if all(m.get(k) == v for k, v in key.items()):
            return m if m["question"] else None
    rows = tool("llint_premise_question.sh", [model_b], [key])
    if not rows:
        return None
    with open(made_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rows[0], ensure_ascii=False) + "\n")
    return rows[0] if rows[0]["question"] else None


def saved(text):
    say(f"  記録しました: {text}\n")


def done():
    print("llint_premise_confirm: recorded one. Next: ask the remaining inferences again with it.", file=sys.stderr)
    sys.exit(3)


def consistent(c, new):
    """前の答えと食い違わないかを確かめ、食い違うならヒトに直してもらう。False なら、今の答えは記録しない。
    LLM の見落としがあるので、2 つのモデルに 2 回ずつ聞き、1 回でも挙がったものを尋ねる。"""
    if not accepted:
        return True
    say("前の答えと食い違わないか確かめています...\n")
    row = {"new": new, "known": accepted}
    with ThreadPoolExecutor(4) as ex:
        found = [r for rows in ex.map(lambda m: tool("llint_premise_conflict.sh", [m], [row]), [model_a, model_b] * 2) for r in rows]
    if not found:
        say("  確かめられませんでした。\n")
    for old in [k for k in accepted if any(k in r["conflicts"] for r in found)]:
        say(f"\n前の答え: {old}\n今の答え: {new}\nこの 2 つは、同時に成り立ちますか？\n")
        if choose(["はい", "いいえ", "分からない"]) != 1:
            continue
        say("\n前の答えを取り消しますか？\n")
        if choose(["はい", "いいえ（今の答えを記録しない）"]):
            return False
        was = current(log, by)[old]
        e = {"ts": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"), "session": session, "by": by, "decision": "reject", "retract": True,
             "reason": new, "premise": old, "proposed": old, "proposer": was["proposer"], "x": was["x"], "y": was["y"]}
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
        log.append(e)
        say(f"  取り消しました: {old}\n")
    return True


def verdict(c, fact):
    """事実を受けて、文章の結論をどうするかを聞く。推論に決着が付けば True。"""
    say(f"\n事実: {fact}\nそれなら、文章の「{c['y']}」は言いすぎですか？\n")
    while True:
        k = choose(["はい（成り立たない）", "いいえ（このままでよい）", "弱めて書けば言える（「概ね」など）", "分からない"])
        if k == 2:
            say("書き方の案を作っています...\n")
            rows = tool("llint_rewrite_propose.sh", [model_b], [{"x": c["x"], "y": c["y"], "fact": fact, "source": c.get("source")}])
            texts = rows[0]["rewrites"] if rows else []
            say("\nどの書き方にしますか。\n")
            n = choose(texts + ["自分で書く", "戻る"])
            text = texts[n] if n < len(texts) else ask("書き方（空行で戻る）> ") if n == len(texts) else ""
            if not text:
                say(f"\n文章の「{c['y']}」は言いすぎですか？\n")
                continue
            record(c, "reject_inference", [c], reason=fact, rewrite=text)
            saved(f"「{c['y']}」を「{text}」に書き直す")
            return True
        if k == 0:
            record(c, "reject_inference", [c], reason=fact)
            saved(f"「{c['x']} → {c['y']}」は認めない")
            return True
        record(c, "verdict", [c], reason=fact, verdict=["", "keep", "", "unknown"][k])
        return False


def pending(c):
    """この推論を崩しうる事実を答えたのに、結論をどうするかをまだ答えていなければ、その事実を返す。"""
    mine = [e for e in log if e["by"] == by and (e["x"], e["y"]) == (c["x"], c["y"])]
    for e in reversed(mine):
        if e["decision"] in ("verdict", "reject_inference"):
            return None
        if e["decision"] == "accept" and e.get("answer") == "はい" and e["premise"] in accepted:
            return e["premise"]
    return None


def ask_yes(c, m):
    """はい(前提が崩れる)の続き。具体例を選んでもらい、結論が言いすぎかを聞く。"""
    asked = {"question": m["question"], "answer": "はい"}
    say("\nそれは、たとえばどれですか。\n")
    k = choose(m["facts"] + ["ほかのこと（自分で書く）", "具体例は言わない"])
    fact = m["facts"][k] if k < len(m["facts"]) else ask("どんなことですか（空行で省く）> ") if k == len(m["facts"]) else ""
    record(c, "none", [c], reason=fact or f"{m['question']} はい", asked=asked)
    if fact and consistent(c, fact):
        record(c, "accept", [c], written=fact, asked=asked)
        saved(fact)
        verdict(c, fact)
        done()


def ask_inference(options):
    """推論 1 つ。質問を 1 つずつ聞く。"""
    c, shown, asked, tries = options[0], set(), False, 0
    while True:
        random.shuffle(options)
        options.sort(key=lambda o: bool(o.get("alone")))  # 推論の言い直しかもしれない候補は後にする
        for o in options:
            shown.add(norm(o["premise"]))
            say("\n質問を作っています...\n")
            m = to_question(o)
            if not m:
                continue
            asked = True
            say(f"\n{m['question']}\n")
            while True:
                k = choose(["はい", "いいえ", "分からない・どちらとも言えない", "元の文章を見る", "あとで"])
                if k != 3:
                    break
                say(f"\n  | {o.get('source') or '（段落なし）'}\n\n  確かめている所: {o['x']}\n    → {o['y']}\n\n{m['question']}\n")
            if k == 0:
                ask_yes(o, m)
            elif k == 1 and not consistent(o, m["statement"]):
                record(o, "unknown", [o], asked={"question": m["question"], "answer": "いいえ（前の答えを残し、記録しない）"})
            elif k == 1:
                record(o, "accept", [o], written=m["statement"], asked={"question": m["question"], "answer": "いいえ"})
                saved(m["statement"])
                done()
            elif k == 2:
                record(o, "unknown", [o], asked={"question": m["question"], "answer": "分からない"})
            else:
                record(o, "defer", [o])
                return
        tries += 1
        # まだ何も聞いていなければ、黙って 1 度だけ作り直す。聞いた後は、続けるかをヒトが決める
        if asked:
            say(f"\n文章の「{c['y']}」について、ほかの質問を作りますか？\n")
        if choose(["はい", "いいえ"]) if asked else tries > 1:
            record(c, "defer", options)
            return
        options = more(c, shown)
        if not options:
            if asked:
                say("ほかの質問は作れませんでした。\n")
            record(c, "defer", [])
            return


if not any(e["session"] == session for e in log):
    say(f"\n知っていることで答えてください。答えは {by} の判断として記録し、文章の確認に使います。取り消しは llint_premise_retract.sh でできます。\n")
try:
    for options in sorted(todo.values(), key=lambda o: not pending(o[0])):  # 結論をどうするかが未回答の推論を先に聞く
        fact = pending(options[0])
        if not fact or not verdict(options[0], fact):
            ask_inference(options)
except (KeyboardInterrupt, EOFError):
    print("llint_premise_confirm: interrupted. The answers so far are in the log. Next: rerun when ready.", file=sys.stderr)
    sys.exit(1)
print("llint_premise_confirm: all asked.", file=sys.stderr)
