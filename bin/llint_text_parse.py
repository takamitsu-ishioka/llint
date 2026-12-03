# LLM が出した命題グラフの候補を検査・正規化し、JSON Lines として stdout に出す。
# llint_text_parse.sh から呼ばれる(stdin = LLM の出力)。
# LLM はコードフェンスや前置きを付けることがあるので、JSON として読める行だけを拾い、
# レコードの形式(llint_records.py)を満たさなければ失敗する。命題は候補であり、確定は人間が行う。
import json
import sys

from llint_records import RecordError, dump, parse_lines


def main():
    raw = sys.stdin.read()
    lines = [ln for ln in raw.splitlines() if ln.strip().startswith("{")]
    if not lines:
        print("llint_text_parse: the LLM returned no JSON lines", file=sys.stderr)
        print("Next: rerun; if it keeps failing, check the input text or the claude CLI.", file=sys.stderr)
        sys.exit(1)
    try:
        meta, props, graphs = parse_lines(lines, "llm")
    except RecordError as ex:
        print(f"llint_text_parse: invalid LLM output: {ex}", file=sys.stderr)
        print("Next: rerun (the LLM output varies), or simplify the input text.", file=sys.stderr)
        sys.exit(1)
    dump(None, props, graphs)
    print(f"llint_text_parse: {len(props)} proposition(s), {len(graphs)} graph(s) (candidates)", file=sys.stderr)
    print("Next: confirm them with llint_proposition_edit.sh, or check them with llint_document_check.sh.", file=sys.stderr)


main()
