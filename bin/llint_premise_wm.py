# 判断のログ(stdin)から、ヒトが認めた前提だけの .wm(S 式)を作る。llint_premise_wm.sh から呼ばれる。
# 同じ文に後から別の判断があれば、最後の判断に従う(保留・どれでもない・推論の棄却は、前提への判断ではないので数えない)。語のまとまりはまだ分けず、文全体を 1 語とする。
import json
import sys

from llint_sexpr import leaf, node, pretty

name, by = sys.argv[1], sys.argv[2]
last, proposers = {}, []
for line in sys.stdin:
    if not line.strip():
        continue
    e = json.loads(line)
    if e["decision"] not in ("accept", "reject") or e["by"] != by:
        continue
    last[e["premise"]] = e["decision"]
    if e["decision"] == "accept":
        who = f"AI ({e['proposer']})" if e["premise"] == e["proposed"] else by
        if who not in proposers:
            proposers.append(who)
kept = [t for t, d in last.items() if d == "accept"]
if not kept:
    print("llint_premise_wm: no accepted premise in the log. Next: accept one with llint_premise_confirm.sh", file=sys.stderr)
    sys.exit(1)
props = [node("PROP", [node("ASSERT", [leaf("1")]), node("PHRASE", [leaf(t)])]) for t in kept]
print(pretty(node("WM", [leaf(name), leaf("、".join(proposers)), leaf(by), node("DOC", props)])))
print(f"llint_premise_wm: {len(kept)} accepted premise(s), signed by {by}", file=sys.stderr)
