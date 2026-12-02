#!/bin/bash
# 自然言語の文書(stdin)を、節構造と句構造の S 式にして stdout に出す。出力は llint_tree_split.sh の入力になる。
# 判断(語の切り方・句・節の係り先)は LLM(claude -p)が表で答え、手順(検査・括弧の組み立て)は Python が決定的に行う。
# LLM に括弧を書かせないので、長い文書でも括弧の数を誤らない。表が本文と食い違えば、誤りを添えて 3 回まで試す。
# 段落ごとに LLM に渡す。見出し・区切り線は捨てる。命題への分割と関係の型の決定は llint_tree_split.sh が行う。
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

system_prompt='You read the clause and phrase structure of a Japanese document and write it as a table. Output the table only: no code fences, no commentary.
Each line has tab-separated columns, one of:
clause<TAB>ID<TAB>PARENT   declare a clause. PARENT is the ID of the clause it is subordinate to, or - for a main clause
phrase<TAB>ID<TAB>LABEL<TAB>WORDS   a phrase of clause ID. LABEL is NP, PP, VP, ADJP or ADVP. WORDS are separated by spaces
conn<TAB>ID<TAB>CONNECTIVE   the word that links subordinate clause ID to its parent (e.g. れば, ので, ため, には, 場合, と, によって)
skip<TAB>WORDS   words that belong to no claim (discourse markers, the 「〜なのは」 of a cleft sentence). Every word of the text must appear in a phrase, conn or skip line
Rules:
- Write the phrase and conn lines in the order of the text. Declare each clause before its first phrase.
- Cut the text; do not rewrite it. The words and connectives, joined in order, must equal the text without punctuation and spaces: keep the inflected form as written (入れれば -> 入れ + conn れば).
- One clause per claim. A condition, means or reason that supports a claim is a subordinate clause of it, never folded into the main clause. The main clause is what follows from it. Example: 「A を活かすと B できます」 -> main B, subordinate A with conn と.
- Japanese is head-final: the predicate phrase (VP or ADJP) is the last phrase of its clause.
- A quoted proposition (「...」という命題) is one NP; do not split it into clauses.
Example for 「ffmpeg を apt で入れれば、問題は起きません。」:
clause	c1	-
clause	c2	c1
phrase	c2	NP	ffmpeg を
phrase	c2	PP	apt で
phrase	c2	VP	入れ
conn	c2	れば
phrase	c1	NP	問題 は
phrase	c1	VP	起き ません'

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" split > "$tmp_dir/paras.jsonl"
total="$(wc -l < "$tmp_dir/paras.jsonl")"
if [ "$total" -eq 0 ]; then
  echo "$(now) $BASENAME: the document has no paragraphs. Next: check the input." >&2
  exit 1
fi
# 段落ごとに LLM に渡す(表が長いと誤りの箇所が増え、やり直しの単位も大きくなる)
n=0
while IFS= read -r para_json; do
  n=$((n + 1))
  para="$(printf '%s' "$para_json" | python3 -c 'import json,sys; print(json.loads(sys.stdin.read()))')"
  ok=""
  printf '%s\n' "$para" > "$tmp_dir/para.txt"
  prompt="$para"
  for try in 1 2 3; do
    echo "$(now) $n/$total try $try: asking claude ($model) to read clause and phrase structure..." >&2
    # --safe-mode: 呼び出し元ディレクトリの CLAUDE.md などを読み込ませない(translate.sh と同じ理由)
    if ! out="$(printf '%s\n' "$prompt" | claude -p --safe-mode --allowedTools "" --model "$model" --system-prompt "$system_prompt" --output-format text)"; then
      echo "$(now) $BASENAME: claude failed. Next: check claude CLI auth/network and retry." >&2
      exit 1
    fi
    # 表の検査と S 式の組み立ては Python(決定的)。誤りは次の試行で LLM に見せる
    if printf '%s\n' "$out" | PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" build "$tmp_dir/para.txt" >> "$tmp_dir/docs.sexpr" 2> "$tmp_dir/err.txt"; then
      cat "$tmp_dir/err.txt" >&2
      ok=1
      break
    fi
    cat "$tmp_dir/err.txt" >&2
    prompt="$para

Your previous table was rejected: $(cat "$tmp_dir/err.txt")
Previous table:
$out"
  done
  if [ -z "$ok" ]; then
    echo "$(now) $BASENAME: paragraph $n/$total failed 3 times. Next: rerun, or shorten the paragraph." >&2
    exit 1
  fi
done < "$tmp_dir/paras.jsonl"
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" join < "$tmp_dir/docs.sexpr"
echo "$(now) $BASENAME: done ($total paragraph(s)). Next: pipe into bin/llint_tree_split.sh connectives.tsv" >&2
