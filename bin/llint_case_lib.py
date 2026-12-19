# llint_case_review.sh・llint_precedent_build.sh から読む。件の番号の付け方と、生きている決定の選び方。
# 決定の 1 行: {"ts", "signer", "case", "rule", "verdict": breaks|fine|unsure|none, "reading", "wish"（none で書いたときだけ）, "question", "answer", "models"}
import hashlib, json


def case_id(c):
    return hashlib.sha256(json.dumps([c["question"], c["answer"], c["rule"]], ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def alive(rulings):
    """件ごとの最後の決定。「分からない」は決定ではないので、数えない。"""
    return {r["case"]: r for r in rulings if r["verdict"] != "unsure"}
