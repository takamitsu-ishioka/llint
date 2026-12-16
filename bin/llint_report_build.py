# 検査の結果を 1 枚のページにする。llint_report_build.sh から呼ばれる。
# 事実を足した前後で「導ける」の数が変わったことは書くが、その事実が原因だとは書かない(答えは揺れるため)。
import json
import sys
from html import escape

from llint_premise_log import current

name, log_path, by, history_path = sys.argv[1:5]


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


log, history = read(log_path), read(history_path)
if not history:
    print("llint_report_build: the history is empty. Next: run llint_sample_review.sh first.", file=sys.stderr)
    sys.exit(2)
run = history[-1]["run"]
rounds = {}  # (x, y) → 集計(古い順)
for r in history:
    rounds.setdefault((r["x"], r["y"]), []).append(r)
rounds = {k: v for k, v in rounds.items() if v[-1]["run"] == run}  # 読み方が変わって無くなった推論は出さない
facts = current(log, by)
rejected = {(e["x"], e["y"]): e for e in log if e["by"] == by and e["decision"] == "reject_inference"}
e = escape


def dots(r):
    return f'<span class="dots" role="img" aria-label="{r["total"]} 回中 {r["yes"]} 回、導けると答えた">' + "".join(
        f'<i class="{"on" if n < r["yes"] else ""}"></i>' for n in range(r["total"])) + f'</span> <b>{r["yes"]}/{r["total"]}</b>'


def change(rs):
    """最後に「導ける」の数が変わった問い直しと、そのとき増えた・消えた事実。"""
    for a, b in reversed(list(zip(rs, rs[1:]))):
        add, gone = ([p for p in y["premises"] if p not in x["premises"]] for x, y in ((a, b), (b, a)))
        if a["yes"] != b["yes"] and (add or gone):
            return (f'<p class="note">{a["yes"]}/{a["total"]} から {b["yes"]}/{b["total"]} に変わった。その間に変わった事実:</p><ul>'
                    + "".join(f"<li>足した: {e(p)}</li>" for p in add) + "".join(f"<li>取り消した: {e(p)}</li>" for p in gone) + "</ul>")
    return ""


def item(k, rs, body):
    r = rs[-1]
    src = f'<details><summary>元の文章</summary><p>{e(r["source"])}</p></details>' if r.get("source") else ""
    return f'<li class="inf"><p class="x">{e(k[0])}</p><p class="y">{e(k[1])}</p><p class="vote">{dots(r)}</p>{body}{src}</li>'


ok, bad, weak, open_ = [], [], [], []
for k, rs in rounds.items():
    r = rs[-1]
    if k in rejected:
        why = rejected[k].get("reason")
        new = rejected[k].get("rewrite")
        (weak if new else bad).append(item(k, rs, (f'<p>書き直す: <strong>{e(new)}</strong></p>' if new else "") + (f'<p class="note">あなたの答え: <strong>{e(why)}</strong></p>' if why else "") + change(rs)))
    elif r["passed"]:
        used = [p for p, n in sorted(r["used"].items(), key=lambda t: -t[1]) if 2 * n > r["yes"]]  # 半分より多くの答えで使われたもの
        ok.append(item(k, rs, '<p class="note">支えた前提:</p><ul>' + "".join(
            f'<li>{e(p)}{"（あなたの答え）" if p in facts else ""}</li>' for p in used) + "</ul>" if used else ""))
    else:
        miss = "".join(f"<li>{e(m)}</li>" for m in r["missing"][:3])
        open_.append(item(k, rs, change(rs) + (f'<p class="note">足りないもの（AI の案）:</p><ul>{miss}</ul>' if miss else "")))
here = [f for f in facts.values() if (f["x"], f["y"]) in rounds]
other = [f for f in facts.values() if (f["x"], f["y"]) not in rounds]


def fact(f):
    q = f'<span class="q">{e(f["question"])} → {e(f["answer"])}</span>' if f.get("question") else ""
    return f"<li>{e(f['premise'])}{q}</li>"


def section(cls, title, items, none):
    return f'<section class="{cls}"><h2><b>{len(items)}</b> {title}</h2>' + (f'<ul class="list">{"".join(items)}</ul>' if items else f"<p>{none}</p>") + "</section>"


print(f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>LLint の結果: {e(name)}</title><style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#0e0e0e);--ink:light-dark(#111,#f2f2f2);--sub:light-dark(#5c5c5c,#a8a8a8);--line:light-dark(#d8d8d8,#333);--red:light-dark(#d1002a,#ff4d6a)}}
*{{box-sizing:border-box;min-width:0}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.7 "Hiragino Sans","Noto Sans JP","Yu Gothic UI",Meiryo,sans-serif}}
main{{max-width:960px;margin:auto;padding:32px 16px 64px}}header{{border-top:8px solid;padding-top:16px}}h1{{font-size:32px;line-height:1.25;margin:0 0 8px}}
h2{{border-top:3px solid;padding-top:8px;margin:48px 0 8px;font-size:22px}}h2 b{{font-size:44px;line-height:1;margin-right:8px}}.bad h2 b,.bad strong{{color:var(--red)}}
ul{{margin:4px 0;padding-left:1.3em}}.list{{list-style:none;padding:0}}.inf{{border-bottom:1px solid var(--line);padding:16px 0}}p{{margin:4px 0;overflow-wrap:anywhere}}
.y{{font-size:19px;font-weight:700}}.y::before{{content:"→ "}}.note,.q,summary,.meta{{color:var(--sub);font-size:14px}}.q{{display:block}}.facts li{{margin:10px 0}}
.dots i{{display:inline-block;width:12px;height:12px;border:2px solid;border-radius:50%;margin-right:3px}}.dots .on{{background:currentColor}}summary{{cursor:pointer;padding:6px 0}}
</style></head><body><main>
<header><h1>{e(name)}: {len(rounds)} つの推論のうち、{len(ok)} つが通り、{len(bad)} つが崩れ、{len(weak)} つが書き直し、{len(open_)} つが未定</h1>
<p class="meta">{e(run)} の検査。答えた人: {e(by)}。丸は、AI に同じ問いを {history[-1]["total"]} 回聞いて「導ける」と答えた数。全部そろったときだけ「通った」とする。</p></header>
{section("bad", "崩れた推論", bad, "ありません。")}
{section("weak", "書き方を弱める推論", weak, "ありません。")}
{section("open", "まだ決まっていない推論", open_, "ありません。")}
{section("ok", "通った推論", ok, "ありません。")}
<section class="facts"><h2><b>{len(here)}</b> この文書であなたが答えた事実</h2><ul>{"".join(map(fact, here))}</ul>
{f'<details><summary>ほかの文書で答えた事実 {len(other)} 件（この判定にも使う）</summary><ul>{"".join(map(fact, other))}</ul></details>' if other else ""}</section>
</main></body></html>""")
print(f"llint_report_build: {len(ok)} passed, {len(bad)} rejected, {len(weak)} to rewrite, {len(open_)} open, {len(facts)} fact(s). Next: open the page in a browser", file=sys.stderr)
