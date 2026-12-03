#!/bin/bash
# 自然言語の文書(stdin)から、命題と命題グラフの候補を LLM(claude -p)で抽出し、JSON Lines で stdout に出す。
# 出力は候補であって確定ではない。確定は llint_proposition_edit.sh で人間が行う。
# 命題グラフの型: supports / requires / contradicts / instance_of / and(llint_records.py を参照)。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
now() { TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M:%S(JST)'; }

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME <model> < document.txt > propositions.jsonl"
    echo "example: $BASENAME sonnet < examples/ffmpeg_doc.md > _ffmpeg_doc.props.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
}

if [ "$#" -ne 1 ]; then
  usage "Wrong number of arguments"
  exit 1
fi
model="$1"
if [ -t 0 ]; then
  usage "stdin is required"
  exit 1
fi

system_prompt='You extract a proposition graph from a document. Output JSON Lines only: one JSON object per line, no code fences, no commentary.
Record kinds:
{"kind":"prop","id":"d1","text":"<one atomic proposition, in the language of the document>","conf":<0..1, how surely the document asserts it>,"w5h1":{"who":"...","what":"...","when":"...","where":"...","why":"...","how":"..."}}
{"kind":"graph","id":"g1","type":"supports|requires|contradicts|instance_of","members":["<premise id>","<conclusion id>"]}
{"kind":"graph","id":"g2","type":"and","members":["<id>","<id>", ...]}   (premises that only together support a conclusion)
Rules:
- One proposition = one claim, action, or condition. Keep the wording close to the document.
- Proposition ids are d1, d2, ... and graph ids g1, g2, ... in order of appearance.
- A member is a proposition id or a graph id: a graph can support another graph (the claim "X leads to Y" itself).
- Order of members: premise first, conclusion second. "requires": the first needs the second.
- Extract only relations the document itself asserts. Do not add knowledge that is not in the document.
- w5h1: split the proposition into who/what/when/where/why/how. Include only the keys the document states; omit the others.
  "what" is the core claim or action without its conditions. Put conditions ("if ...", "in the case of ...") in "when", means in "how".'

tmp_in="$(mktemp)"
trap 'rm -f "$tmp_in"' EXIT
cat > "$tmp_in"

echo "$(now) $BASENAME: asking claude ($model) to extract propositions..." >&2
# --safe-mode: 呼び出し元ディレクトリの CLAUDE.md などを読み込ませない(translate.sh と同じ理由)
if ! claude -p --safe-mode --allowedTools "" --model "$model" --system-prompt "$system_prompt" --output-format text < "$tmp_in" \
    | PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_parse.py"; then
  echo "$(now) $BASENAME: failed." >&2
  exit 1
fi
