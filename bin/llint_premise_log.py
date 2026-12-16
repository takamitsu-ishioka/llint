# 前提の判断のログを読む。llint_premise_*.py から import する。
def current(log, by):
    """<by> がいま認めている前提(文 → 認めた記録)。同じ文は最後の判断に従う。後から取り消せば(reject)外れる。
    あとで・どれでもない・推論の棄却は、前提への判断ではないので数えない。"""
    last = {}
    for e in log:
        if e["by"] == by and e["decision"] in ("accept", "reject"):
            last.pop(e["premise"], None)
            if e["decision"] == "accept":
                last[e["premise"]] = e
    return last


def retracted(log, by):
    """一度認めて取り消した前提。文 → 理由(空のこともある)。"""
    now = current(log, by)
    return {e["premise"]: e.get("reason") or "" for e in log if e["by"] == by and e.get("retract") and e["premise"] not in now}
