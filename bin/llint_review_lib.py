# llint_review.sh・llint_review_status.sh から読む。答えの記録（JSON Lines、追記だけ）から、命題ごとの状態を決める。
# 記録の 1 行: {"ts", "signer", "doc", "id", "sha256"(答えたときの文), "text", "answer": ok|fix|later|none, "new_text"}
# 状態: ok = 今の文を認めた記録がある / changed = 前に別の文を認めた / new = 一度も認めていない。
# 認めたとみなす答え: ok（その時の文）と fix（ヒトが書いた new_text。一覧がその文に直されたら認めたことになる）。
import hashlib, json, os


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_log(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def statuses(doc, log):
    """命題 id ごとに (状態, 前に認めた文, 認めた人) を返す。"""
    accepted = {}
    for r in log:
        if r.get("answer") == "ok":
            accepted[r["id"]] = (r["text"], r["signer"])
        elif r.get("answer") == "fix" and r.get("new_text"):
            accepted[r["id"]] = (r["new_text"], r["signer"])
    out = {}
    for pid, p in doc["props"].items():
        if pid not in accepted:
            out[pid] = ("new", None, None)
        elif sha(accepted[pid][0]) == sha(p["text"]):
            out[pid] = ("ok", None, accepted[pid][1])
        else:
            out[pid] = ("changed", accepted[pid][0], accepted[pid][1])
    return out
