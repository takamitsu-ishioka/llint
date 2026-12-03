# llint_commonsense_propose.sh の下請け。LLM が返した 1 行 1 命題(stdin)を、署名の無い .wm(JSON Lines)にする。
# 引数: <model> <conf>。id は c1, c2, ...(ヒトが与えた前提の p1.. と区別する)。番号・箇条書きの記号は外す。
import json
import re
import sys

model, conf = sys.argv[1], float(sys.argv[2])
lines = [re.sub(r"^\s*(?:[-*・]|\d+[.)．])\s*", "", l).strip() for l in sys.stdin]
lines = [l for l in lines if l and not l.startswith("```")]
if not lines:
    print("llint_commonsense_propose: the LLM returned no proposition", file=sys.stderr)
    sys.exit(1)
print(json.dumps({"kind": "meta", "name": "commonsense", "proposed_by": f"AI ({model})", "signed_by": None,
                  "note": "読み手が無意識に補う常識。AI の提案で、ヒトの署名が無い"}, ensure_ascii=False))
for i, text in enumerate(lines, 1):
    print(json.dumps({"kind": "prop", "id": f"c{i}", "text": text, "conf": conf}, ensure_ascii=False))
print(f"llint_commonsense_propose: {len(lines)} proposition(s), conf {conf}, unsigned", file=sys.stderr)
