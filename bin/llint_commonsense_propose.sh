#!/bin/bash
# 文書(stdin)を読むときに読み手が無意識に補う常識を、LLM(claude -p)に命題として挙げさせ、.wm(JSON Lines)で stdout に出す。
# 出力は AI の提案であり、ヒトの署名が無い(meta の signed_by が null)。確信度は引数 <conf> で一律に与える。
# 規則 unstated_assumption(llint_document_check.sh)は、署名の無い .wm にしかつながらない根を「弱い指摘」として残す。
# 何が常識かを LLM が決めるので、著者の持ち込みを常識と言ってしまうことがある。ヒトが見て署名するまで、強い根拠にしない。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
now() { TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M:%S(JST)'; }

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME <model> <conf 0..1> < document.txt > commonsense.wm.jsonl"
    echo "example: $BASENAME sonnet 0.8 < examples/consultation_wait.md > examples/consultation_wait.commonsense.wm.jsonl"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
}

if [ "$#" -ne 2 ]; then
  usage "Wrong number of arguments"
  exit 1
fi
model="$1"
conf="$2"
if ! [[ "$conf" =~ ^(0(\.[0-9]+)?|1(\.0+)?)$ ]]; then
  usage "conf must be a number in [0, 1]: $conf"
  exit 1
fi
if [ -t 0 ]; then
  usage "stdin is required"
  exit 1
fi

system_prompt='You list the background common sense that an ordinary reader takes for granted while reading a document. Output lines only: one proposition per line, no numbering, no commentary.
Rules:
- Write general knowledge about the world that the document relies on but does not state. Example for a document about hospital visits: 患者は診察を受けるために病院に来る
- Do not include the document'"'"'s own claims, proposals, designs or conclusions, even if they sound reasonable. If unsure whether something is common sense or the author'"'"'s idea, leave it out.
- One short declarative sentence in the language of the document. A rule may be written as 「X ならば Y」.
- At most 30 lines.'

echo "$(now) $BASENAME: asking claude ($model) for background common sense..." >&2
# --safe-mode: 呼び出し元ディレクトリの CLAUDE.md などを読み込ませない(translate.sh と同じ理由)
if ! out="$(claude -p --safe-mode --allowedTools "" --model "$model" --system-prompt "$system_prompt" --output-format text)"; then
  echo "$(now) $BASENAME: claude failed. Next: check claude CLI auth/network and retry." >&2
  exit 1
fi
printf '%s\n' "$out" | PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_commonsense_propose.py" "$model" "$conf"
echo "$(now) $BASENAME: done. Next: review the propositions; sign the .wm (signed_by) only if a human accepts them." >&2
