#!/bin/bash
# 自然言語の文書(stdin)を、節構造と句構造の S 式に LLM(claude -p)で変換し、stdout に出す。
# 出力は llint_tree_split.sh の入力になる。LLM の役目は「構造を読む」ことだけで、
# 命題への分割と関係の型の決定は llint_tree_split.sh が決定的に行う。
# 段落ごとに LLM に渡し、読めない出力の段落は 3 回まで試す。見出し・区切り線は捨てる。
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
SUB    = (sub CONNECTIVE CLAUSE) CONNECTIVE is the word that links the subordinate clause to this clause, as written (e.g. れば, ので, ため, には, 場合, と, によって)
TREE   = (LABEL CHILD ...)       LABEL is S, NP, PP, VP, ADJP or ADVP; CHILD is a TREE or a word
Rules:
- One CLAUSE per claim. Conditions and reasons that support a claim are separate subordinate clauses, never folded into the main clause.
- Leave the connective out of the subordinate TREE (it goes in SUB). Example: 「A で入れれば、問題は起きません」 -> (clause (S (NP 問題 は) (VP 起き ません)) (sub れば (clause (S (PP A で) (VP 入れる)))))
- Keep TREE flat: exactly two levels. (S PHRASE ...) where every PHRASE is (LABEL word ...) with words only, no nested phrases. A long phrase stays one phrase.
- Japanese is head-final: put the predicate phrase (VP or ADJP) last in S.
- A quoted proposition (「...」という命題) is one NP of words; do not parse inside it.
- In (sub ...), the subordinate clause is the condition, means or reason; the main clause is what follows from it. Example: 「A を活かすと B できます」 -> main B, sub と A.
- Separate words and particles with spaces. Put a word in double quotes only if it contains spaces or parentheses.
- Keep the words of the document. Do not add or drop content.'

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" split > "$tmp_dir/paras.jsonl"
total="$(wc -l < "$tmp_dir/paras.jsonl")"
if [ "$total" -eq 0 ]; then
  echo "$(now) $BASENAME: the document has no paragraphs. Next: check the input." >&2
  exit 1
fi
# 段落ごとに LLM に渡す(長い文書を一度に渡すと括弧の数を誤る)。読めない出力は 1 段落につき 3 回まで試す
n=0
while IFS= read -r para_json; do
  n=$((n + 1))
  para="$(printf '%s' "$para_json" | python3 -c 'import json,sys; print(json.loads(sys.stdin.read()))')"
  ok=""
  for try in 1 2 3; do
    echo "$(now) $n/$total try $try: asking claude ($model) to parse clause and phrase structure..." >&2
    # --safe-mode: 呼び出し元ディレクトリの CLAUDE.md などを読み込ませない(translate.sh と同じ理由)
    if ! out="$(printf '%s\n' "$para" | claude -p --safe-mode --allowedTools "" --model "$model" --system-prompt "$system_prompt" --output-format text)"; then
      echo "$(now) $BASENAME: claude failed. Next: check claude CLI auth/network and retry." >&2
      exit 1
    fi
    if printf '%s\n' "$out" | PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" extract >> "$tmp_dir/docs.sexpr"; then
      ok=1
      break
    fi
  done
  if [ -z "$ok" ]; then
    echo "$(now) $BASENAME: paragraph $n/$total failed 3 times. Next: rerun, or shorten the paragraph." >&2
    exit 1
  fi
done < "$tmp_dir/paras.jsonl"
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" join < "$tmp_dir/docs.sexpr"
echo "$(now) $BASENAME: done ($total paragraph(s)). Next: pipe into bin/llint_tree_split.sh connectives.tsv" >&2
