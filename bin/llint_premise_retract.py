# 認めた前提の一覧を端末に出し、ヒトが選んだものを取り消す。llint_premise_retract.sh から呼ばれる。
# 階層化入力モデル: 選択フレーム(前提 / どれも取り消さない) → 入力フレーム(理由。空行で戻る)
# ログは追記専用なので、認めた記録は消さず、取り消しの記録(decision = reject, retract = true)を足す。
import json
import sys
from datetime import datetime, timedelta, timezone

from llint_premise_log import current

log_path, by = sys.argv[1], sys.argv[2]
with open(log_path, encoding="utf-8") as f:
    now = list(current([json.loads(l) for l in f if l.strip()], by).values())
if not now:
    print(f"llint_premise_retract: {by} has no accepted premise. Nothing to do.", file=sys.stderr)
    sys.exit(0)
try:
    tty_in, tty_out = open("/dev/tty", encoding="utf-8"), open("/dev/tty", "w", encoding="utf-8")
except OSError:
    print("llint_premise_retract: no terminal (/dev/tty) for the dialog\nNext: run it from an interactive terminal.", file=sys.stderr)
    sys.exit(2)


def ask(prompt):
    tty_out.write(prompt)
    tty_out.flush()
    return tty_in.readline().strip()


while True:
    tty_out.write("\nいま認めている前提です。どれを取り消しますか。\n\n" + "".join(f"  {n}  {e['premise']}\n" for n, e in enumerate(now, 1))
                  + f"  {len(now) + 1}  どれも取り消さない\n")
    k = ask("番号 > ")
    if not (k.isascii() and k.isdigit() and 1 <= int(k) <= len(now)):
        print("llint_premise_retract: nothing changed.", file=sys.stderr)
        sys.exit(0)
    e = now[int(k) - 1]
    reason = ask("取り消す理由（候補を出し直すときに LLM に渡す。空行で戻る）> ")
    if reason:
        break
out = {"ts": datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S"), "session": None, "by": by, "decision": "reject",
       "retract": True, "reason": reason, "premise": e["premise"], "proposed": e["premise"], "proposer": e["proposer"], "x": e["x"], "y": e["y"]}
with open(log_path, "a", encoding="utf-8") as f:
    f.write(json.dumps(out, ensure_ascii=False) + "\n")
print(f"llint_premise_retract: retracted: {e['premise']}\nNext: rerun llint_premise_review.sh; the inferences are judged again without it.", file=sys.stderr)
