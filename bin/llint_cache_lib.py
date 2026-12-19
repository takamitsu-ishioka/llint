# llint_cache_issue.sh・llint_cache_check.sh・llint_answer_check.sh から読む。写し(キャッシュ)の形と、印の確かめ方。
import hashlib, json, os
TEXT, WM, PRECEDENTS, STAMP, BIN = "CLAUDE.md", "constitution.wm.jsonl", "constitution.precedents.jsonl", "llint_issue.json", "llint_bin"


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def load_stamp(d):
    """印を読み、写しが発行したときのままかを確かめる。違えば ValueError。"""
    with open(os.path.join(d, STAMP), encoding="utf-8") as f:
        s = json.load(f)
    for name in (TEXT, WM, PRECEDENTS):
        if digest(os.path.join(d, name)) != s["sha256"][name]:
            raise ValueError(f"{name} is not what LLint issued")
    return s
