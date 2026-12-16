# 通っていない推論(stdin のふるい済みの候補)の足りない前提を、はい・いいえ で答えられる質問にしてヒトに聞く。llint_premise_confirm.sh から呼ばれる。
# 前提の文や「一般に成り立つか」は判断させない。候補を、経験で答えられる質問(反例があるか)に直してから聞く。
# 階層化入力モデル:
#   選択フレーム(はい / いいえ / 分からない / 元の文章を見る / あとで)
#     → いいえ: 質問を打ち消した文(答えたとおりの文)を前提として記録する
#     → はい: 選択フレーム(具体例 / ほかのことを書く / 具体例は言わない) → 選んだ事実を前提として記録する
#         → ほかのことを書く: 事実の文に整えた案を見せる選択フレーム(はい / 書いたとおりに記録する / 書き直す / 記録しない)
#         → 選択フレーム(それなら、文章の結論は言いすぎか: はい / いいえ / 弱めて書けば言える / 分からない)
#             → 弱めて書けば言える: 選択フレーム(書き方の案 / 自分で書く / 戻る)
#   記録する直前に、前の答えと食い違わないかを LLM 2 つに確かめさせ、食い違いそうなら:
#     選択フレーム(同時に成り立つか: はい / いいえ / 分からない) → いいえ: 選択フレーム(前の答えを取り消すか: はい / いいえ = 今の答えを記録しない)
# 待たせない工夫(並列: 待つ必要のないものを待たない):
#   質問を見せている間に、どう答えても次の質問がすぐ出せるよう、答えの場合ごとに次の質問を作っておく。食い違いの確認も先に済ませる。
#   事実を記録したら、問い直しは裏で進め、その間はほかの推論について聞く。答えたばかりの推論は、問い直しが終わるまで聞かない。
# ログの decision: accept = 前提を認めた、none = 候補は崩れた(はい)、unknown = 分からない、reject_inference = 推論を認めない(rewrite があれば、弱めて書き直す)、
#   same = 2 つの文は同じことを言っている(前の文だけを残す)、
#   verdict = 事実があっても結論はこのまま(keep)か分からない(unknown)、defer = あとで。
#   question と answer に、聞いた質問と答えを残す。整えて記録した文には、元の言葉を raw に残す。
import json
import os
import random
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from llint_premise_log import current, retracted
from llint_terminal import open_terminal

log_path, by, session, model_a, model_b, work_dir = sys.argv[1:7]
judge_cmd = sys.argv[7:]
cache_path, tallies_path, made_path = (os.path.join(work_dir, f) for f in ("cache.jsonl", "tallies.jsonl", "questions.jsonl"))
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


def facts_changed(start=True):
    """認めている事実が変わった。一覧を作り直し、裏で問い直す。"""
    accepted[:] = current(log, by)
    gone.clear()
    gone.update(retracted(log, by))
    judge.wanted += 1
    if start:
        judge.poll()


class Judge:
    """裏での問い直し。一度に 1 つだけ動かし、動いている間に増えた事実は、次の 1 回でまとめて問い直す。"""

    def __init__(self):
        self.wanted = self.judged = self.started = 0  # 事実が変わった回数で数える
        self.proc = None

    def poll(self):
        if self.proc and self.proc.poll() is not None:
            if self.proc.returncode:
                say(f"  問い直しに失敗しました（{work_dir}/judge.log）。答えは残っています。\n")
            self.proc, self.judged = None, self.started
        if not self.proc and self.judged < self.wanted:
            self.started = self.wanted
            with open(os.path.join(work_dir, "judge.log"), "a", encoding="utf-8") as f:
                self.proc = subprocess.Popen(judge_cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=f)

    def wait(self, until):
        self.poll()
        while self.judged < until:
            self.proc.wait()
            self.poll()


judge = Judge()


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
    if decision == "accept":
        facts_changed()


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


pool = ThreadPoolExecutor(8)
lock = threading.Lock()
prepared = {}  # 作りかけ・作り終えた質問と、食い違いの確認


def asked_before(now=None, answer=None):
    """もう聞いた質問と答え。now は、いま画面に出している質問(答えの場合ごとに先読みするため)。取り消した事実の質問は、また聞いてよい。"""
    out = {e["question"]: e["answer"] for e in log if e["by"] == by and e.get("question")}
    for e in log:
        if e["by"] == by and e["decision"] == "accept" and e["premise"] in gone:
            out.pop(e.get("question"), None)
    if now:
        out[now] = answer
    return [{"question": q, "answer": a} for q, a in out.items()]


def make_question(key):
    """候補を質問に直す。もう答えの分かっていることや、前と同じ質問なら、question は null。
    いいえ の文だけで推論が導けるとは限らない。記録するのは答えたとおりの文で、足りるかどうかは問い直しで分かる。"""
    with lock:
        made = []
        if os.path.exists(made_path):
            with open(made_path, encoding="utf-8") as f:
                made = read_jsonl(f)
    for m in made:
        if all(m.get(k) == v for k, v in key.items()):
            return m
    rows = tool("llint_premise_question.sh", [model_b], [key])
    if not rows:
        return None
    with lock, open(made_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rows[0], ensure_ascii=False) + "\n")
    return rows[0]


def prepare_question(c, known, asked):
    k = ("q", c["premise"], c["x"], c["y"], *known, *(a["question"] + a["answer"] for a in asked))
    if k not in prepared:
        prepared[k] = pool.submit(make_question, {"premise": c["premise"], "x": c["x"], "y": c["y"], "source": c.get("source"), "known": list(known), "asked": asked})
    return prepared[k]


def prepare_conflict(new, known):
    """LLM の見落としがあるので、2 つのモデルに 2 回ずつ聞く。"""
    k = ("c", new, *known)
    if k not in prepared:
        prepared["s", new, *known] = pool.submit(tool, "llint_premise_same.sh", [model_b], [{"new": new, "known": list(known)}]) if known else None
        prepared[k] = [pool.submit(tool, "llint_premise_conflict.sh", [m], [{"new": new, "known": list(known)}]) for m in [model_a, model_b] * 2] if known else []
    return prepared[k]


def saved(text):
    say(f"  記録しました: {text}\n")


def consistent(c, new):
    """前の答えと同じでないか、食い違わないかを確かめ、ヒトに決めてもらう。False なら、今の答えは記録しない。
    LLM の見落としがあるので、2 つのモデルに 2 回ずつ聞き、1 回でも挙がったものを尋ねる。"""
    if not accepted:
        return True
    jobs = prepare_conflict(new, accepted)
    if not all(j.done() for j in jobs):
        say("前の答えと食い違わないか確かめています...\n")
    found = [r for j in jobs for r in j.result()]
    job = prepared.get(("s", new, *accepted))
    for old in [k for r in (job.result() if job else []) for k in r["same"]]:
        say(f"\n前の答え: {old}\n今の答え: {new}\nこの 2 つは、同じことを言っていますか？\n")
        if choose(["はい（前の答えだけを残す）", "いいえ", "分からない"]) == 0:
            record(c, "same", [c], same=[new, old])
            saved(f"「{new}」は「{old}」と同じ")
            return False
    if not found:
        say("  確かめられませんでした。\n")
    for old in [k for k in list(accepted) if any(k in r["conflicts"] for r in found)]:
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
        facts_changed(start=False)  # すぐ後に今の答えを記録するので、問い直しはそのときにまとめる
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


def ask_fact(question):
    """自分で書いてもらった言葉を、後でそれだけ読んでも分かる事実の文に整え、確かめてもらう。(記録する文, 書いた言葉) を返す。記録しないなら文は空。"""
    while True:
        raw = ask("どんなことですか（空行で省く）> ")
        if not raw:
            return "", ""
        say("文を整えています...\n")
        rows = tool("llint_fact_shape.sh", [model_b], [{"question": question, "written": raw}])
        fact = rows[0]["fact"] if rows else raw  # 整えられなければ、書いたとおりに扱う
        if fact and norm(fact) == norm(raw):
            return fact, raw
        options = {"書いたとおりに記録する": raw, "書き直す": None, "記録しない": ""}
        if fact:
            prepare_conflict(fact, accepted)
            say(f"\n記録する文: {fact}\n言いたいことと合っていますか？\n")
            options = {"はい": fact, **options}
        else:
            say("\n事実を述べた文として読み取れませんでした。どうしますか？\n")
        chosen = list(options.values())[choose(list(options))]
        if chosen is not None:
            return chosen, raw


def ask_yes(c, m):
    """はい(前提が崩れる)の続き。具体例を選んでもらい、結論が言いすぎかを聞く。"""
    asked = {"question": m["question"], "answer": "はい"}
    for f in m["facts"]:
        prepare_conflict(f, accepted)
    say("\nそれは、たとえばどれですか。\n")
    k = choose(m["facts"] + ["ほかのこと（自分で書く）", "具体例は言わない"])
    fact, raw = (m["facts"][k], "") if k < len(m["facts"]) else ask_fact(m["question"]) if k == len(m["facts"]) else ("", "")
    if raw and raw != fact:
        asked["raw"] = raw
    record(c, "none", [c], reason=fact or f"{m['question']} はい", asked=asked)
    if not fact:
        return
    if consistent(c, fact):
        record(c, "accept", [c], written=fact, asked=asked)
        saved(fact)
        for x in upcoming(c):  # 自分で書いた事実は先読みできないので、結論を聞いている間に作り始める
            prepare_question(x, accepted, asked_before())
        verdict(c, fact)
    elif log[-1]["decision"] == "same":  # 前に認めた事実と同じなので、その事実で結論を聞く
        verdict(c, log[-1]["same"][1])


class Inference:
    def __init__(self, options):
        random.shuffle(options)
        self.options = sorted(options, key=lambda o: bool(o.get("alone")))  # 推論の言い直しかもしれない候補は後にする
        self.c = options[0]
        self.shown, self.asked, self.tries, self.closed = set(), False, 0, False
        self.touched = 0  # 最後に事実を答えたときの judge.wanted。問い直しがここに追いつくまでは聞かない

    def left(self):
        down = turned_down(self.c["x"], self.c["y"]) | {norm(p) for p in accepted}
        return [o for o in self.options if norm(o["premise"]) not in self.shown | down]


def upcoming(c):
    """c の推論の次に聞く候補。問い直しを待っていない推論のうち、並びの先頭のもの。"""
    return [x for i in sorted(todo, key=lambda i: i.touched > judge.judged) if (i.c["x"], i.c["y"]) != (c["x"], c["y"]) and not i.closed
            for x in i.left()[:1]][:1]


def look_ahead(inf, o, m):
    """いまの質問にどう答えても、次の質問がすぐ出せるように作っておく。"""
    prepare_conflict(m["statement"], accepted)
    rest = [x for x in inf.left() if x is not o][:1]
    other = upcoming(inf.c)
    for x in rest or other:
        prepare_question(x, accepted, asked_before(m["question"], "分からない"))
    for x in other:  # いいえ、はい(具体例ごと)
        for fact, answer in [(m["statement"], "いいえ"), *((f, "はい") for f in m["facts"])]:
            prepare_question(x, [*accepted, fact], asked_before(m["question"], answer))


def step(inf):
    """推論 1 つについて、質問を 1 つ聞く。"""
    c = inf.c
    fact = pending(c)
    if fact and verdict(c, fact):
        inf.closed = True
        return
    left = inf.left()
    if not left:
        inf.tries += 1
        # まだ何も聞いていなければ、黙って 1 度だけ作り直す。聞いた後は、続けるかをヒトが決める
        if inf.asked:
            say(f"\n文章の「{c['y']}」について、ほかの質問を作りますか？\n")
        if choose(["はい", "いいえ"]) if inf.asked else inf.tries > 1:
            record(c, "defer", inf.options)
            inf.closed = True
            return
        inf.options = more(c, inf.shown)
        if not inf.options:
            if inf.asked:
                say("ほかの質問は作れませんでした。\n")
            record(c, "defer", [])
            inf.closed = True
        return
    o = left[0]
    job = prepare_question(o, accepted, asked_before())
    if not job.done():
        say("\n質問を作っています...\n")
    m = job.result()
    inf.shown.add(norm(o["premise"]))
    if m and m.get("same_as"):
        say(f"\n（前に答えた質問と同じことなので、聞きません: {m['same_as']['question']} → {m['same_as']['answer']}）\n")
    if not m or not m["question"]:
        return
    inf.asked = True
    look_ahead(inf, o, m)
    say(f"\n{m['question']}\n")
    while True:
        k = choose(["はい", "いいえ", "分からない・どちらとも言えない", "元の文章を見る", "あとで"])
        if k != 3:
            break
        say(f"\n  | {o.get('source') or '（段落なし）'}\n\n  確かめている所: {o['x']}\n    → {o['y']}\n\n{m['question']}\n")
    before = judge.wanted
    if k == 0:
        ask_yes(o, m)
    elif k == 1 and not consistent(o, m["statement"]):
        record(o, "unknown", [o], asked={"question": m["question"], "answer": "いいえ" if log[-1]["decision"] == "same" else "いいえ（前の答えを残し、記録しない）"})
    elif k == 1:
        record(o, "accept", [o], written=m["statement"], asked={"question": m["question"], "answer": "いいえ"})
        saved(m["statement"])
    elif k == 2:
        record(o, "unknown", [o], asked={"question": m["question"], "answer": "分からない"})
    else:
        record(o, "defer", [o])
        inf.closed = True
    if judge.wanted > before:
        inf.touched = judge.wanted
    inf.closed |= closed(c["x"], c["y"])


def finish(code, message):
    """答えを反映し終えてから終わる。作りかけの質問は待たない。"""
    try:
        if judge.judged < judge.wanted:
            say("最後の答えを反映しています（待たずに終えるなら Ctrl+C）...\n")
            judge.wait(judge.wanted)
    except KeyboardInterrupt:
        judge.proc.terminate()
    print(message, file=sys.stderr, flush=True)
    os._exit(code)


if not any(e["session"] == session for e in log):
    say(f"\n知っていることで答えてください。答えは {by} の判断として記録し、文章の確認に使います。取り消しは llint_premise_retract.sh でできます。\n")
todo = sorted(map(Inference, todo.values()), key=lambda i: not pending(i.c))  # 結論をどうするかが未回答の推論を先に聞く
try:
    while True:
        judge.poll()
        with open(tallies_path, encoding="utf-8") as f:
            passed = {(r["x"], r["y"]) for l in f if l.endswith("\n") for r in [json.loads(l)] if r["passed"]}
        live = [i for i in todo if not i.closed and (i.c["x"], i.c["y"]) not in passed]
        ready = [i for i in live if i.touched <= judge.judged]
        if ready:
            step(ready[0])
        elif live:
            say("\n答えを反映しています...\n")
            judge.wait(min(i.touched for i in live))
        else:
            break
except (KeyboardInterrupt, EOFError):
    finish(1, "llint_premise_confirm: interrupted. The answers so far are in the log. Next: rerun when ready.")
finish(0, "llint_premise_confirm: all asked.")
