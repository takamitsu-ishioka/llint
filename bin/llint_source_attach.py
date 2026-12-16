# 命題(stdin の命題グラフ)に、その命題がある本文の段落を付ける。llint_source_attach.sh から呼ばれる。
# 命題は段落の順に並んでいるので、今の段落から先へ向かって探す。続きの文字列として見つかる段落を優先し、無ければ文字が順に現れる段落を採る。
import json
import re
import sys

from llint_records import RecordError, dump, parse_lines

IGNORED = re.compile(r"[\s、。，．,.「」『』（）()！？!?・：:；;`\"'*\-—…]")


def in_order(part, whole):
    it = iter(whole)
    return all(ch in it for ch in part)


try:
    paras = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
    meta, props, graphs = parse_lines(sys.stdin, "stdin")
except (RecordError, OSError, json.JSONDecodeError) as ex:
    print(f"llint_source_attach: {ex}\nNext: fix the input, then rerun.", file=sys.stderr)
    sys.exit(2)
flat = [IGNORED.sub("", p) for p in paras]
at, lost = 0, []
for i, p in props.items():
    t = IGNORED.sub("", p["text"])
    k = next((n for n in range(at, len(flat)) if t in flat[n]), None)
    if k is None:
        k = next((n for n in range(at, len(flat)) if in_order(t, flat[n])), None)
    if k is None:
        lost.append(i)
        continue
    at = k
    p["source"] = {"before": paras[k - 1] if k else "", "text": paras[k]}
dump(meta, props, graphs)
print(f"llint_source_attach: {len(props) - len(lost)}/{len(props)} proposition(s) located" + (f", not found: {', '.join(lost)}" if lost else ""), file=sys.stderr)
print("Next: llint_reading_questions.sh", file=sys.stderr)
