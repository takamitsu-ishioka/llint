#!/bin/bash
# 自然言語の文書(stdin)を、節構造と句構造の S 式に LLM(claude -p)で変換し、stdout に出す。
# 出力は llint_tree_split.sh の入力になる。LLM の役目は「構造を読む」ことだけで、
# 命題への分割と関係の型の決定は llint_tree_split.sh が決定的に行う。
set -euo pipefail

BASENAME="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
now() { TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M:%S(JST)'; }

usage() {
  {
    echo "$BASENAME: $1"
    echo "usage: $BASENAME <model> < document.txt > document.sexpr"
    echo "example: $BASENAME sonnet < examples/ffmpeg_doc.md | bin/llint_tree_split.sh connectives.tsv"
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

system_prompt='You parse a document into an S-expression of clauses and phrase structure. Output the S-expression only: no code fences, no commentary.
Grammar:
(doc CLAUSE ...)
CLAUSE = (clause TREE SUB ...)   TREE is the phrase-structure tree of this clause alone; SUB is a subordinate clause attached to it
SUB    = (sub CONNECTIVE CLAUSE) CONNECTIVE is the word that links the subordinate clause to this clause, as written (e.g. れば, ので, ため, には, 場合)
TREE   = (LABEL CHILD ...)       LABEL is S, NP, PP, VP, ADJP or ADVP; CHILD is a TREE or a word
Rules:
- One CLAUSE per claim. Conditions and reasons that support a claim are separate subordinate clauses, never folded into the main clause.
- Leave the connective out of the subordinate TREE (it goes in SUB). Example: 「A で入れれば、問題は起きません」 -> (clause (S (NP 問題 は) (VP 起き ません)) (sub れば (clause (S (PP A で) (VP 入れる)))))
- Japanese is head-final: in every TREE, the head is the last child. In a clause TREE, put the predicate (VP or ADJP) last.
- Separate words and particles with spaces. Put a word in double quotes only if it contains spaces or parentheses.
- Keep the words of the document. Do not add or drop content.'

tmp_in="$(mktemp)"
trap 'rm -f "$tmp_in"' EXIT
cat > "$tmp_in"

echo "$(now) $BASENAME: asking claude ($model) to parse clause and phrase structure..." >&2
# --safe-mode: 呼び出し元ディレクトリの CLAUDE.md などを読み込ませない(translate.sh と同じ理由)
if ! out="$(claude -p --safe-mode --allowedTools "" --model "$model" --system-prompt "$system_prompt" --output-format text < "$tmp_in")"; then
  echo "$(now) $BASENAME: failed. Next: check claude CLI auth/network and retry." >&2
  exit 1
fi
if ! printf '%s\n' "$out" | PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py"; then
  exit 1
fi
echo "$(now) $BASENAME: done. Next: pipe into bin/llint_tree_split.sh connectives.tsv" >&2
