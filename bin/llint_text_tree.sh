#!/bin/bash
# 自然言語の文書(stdin)を、節構造と語のまとまり(入れ子)の S 式にして stdout に出す。出力は llint_tree_split.sh の入力になる。
# 判断(語の切り方・語のまとめ方・節の係り先)は LLM(claude -p)が 1 行 1 節で答え、
# 手順(検査・括弧の補修・S 式の組み立て・pretty print)は Python が決定的に行う。
# 括弧の数え間違いは行ごとにスクリプトが直す。本文と食い違うなど直せない誤りは、誤りを添えて 3 回まで試す。
# 段落ごとに LLM に渡す(前の段落は指示語の文脈として添える)。指示語の指示先は LLM が書き、本文にあることを Python が検査する。見出し・区切り線は捨てる。命題への分割と命題グラフの型の決定は llint_tree_split.sh が行う。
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

system_prompt='You read the clause structure and the grouping of words in a Japanese document. Output lines only: no code fences, no commentary.
One line per clause, five tab-separated columns:
ID<TAB>PARENT<TAB>CONNECTIVE<TAB>ASSERT<TAB>BODY
- ID: c1, c2, ... PARENT: the ID of the clause (or AND) this one is subordinate to, or - for a main clause
- CONNECTIVE: the word that links a subordinate clause to its parent, as written (e.g. れば, ば, ので, ため, には, 場合, と, によって); - for a main clause
- A clause may support a link rather than a clause: write PARENT as cX->cY when the clause backs the claim "cX leads to cY" itself. Example: in 「検査は短い。これを先に済ませれば、待ちは場所を問わない」, 「検査は短い」 backs the link (これを先に済ませれ -> 待ちは場所を問わない), so its PARENT is c2->c1. Its CONNECTIVE may be - when no word links it. Only a cX->cY line may have - as CONNECTIVE; a line whose PARENT is a clause ID always has a connective
- ASSERT: the role of this clause in the reasoning, a number from 0 to 1. 1 = put forward as holding (a reason given with ので, a main clause stated as fact); 0 = put forward only as a supposition (もし〜ならば). Steps the author expects or recommends fall in between. Judge each clause from the text, not from the connective alone. Ignore hedges of the speaker (と思う, らしい, かもしれない): 「X らしいので Y」 still puts X forward as holding
- BODY: the words of the clause separated by spaces. Group words that belong together with ( ). Nest groups to show what modifies what: 「情報と自由の欠如」 meaning the lack of both is ((情報 と 自由) の 欠如)
- A demonstrative or pronoun (これ, それ, この非対称性, ...) is written {WORDS = REFERENT}: WORDS as written, REFERENT the words it refers to, copied from the text (the preceding text included). Example: {これ = 検査} を 先に 片付けて しまえ
- Cleft sentence 「B のは、A からです」: B is the main clause, A is subordinate to it with connective から, and the words のは and です go to a skip line. Never make です a clause of its own. Example for 「売上が落ちたのは、雨が続いたからです。」:
c1	-	-	1	(売上 が) 落ちた
c2	c1	から	1	(雨 が) 続いた
skip	-	-	-	のは です
- But when the reason is denied (「B のは、A からではありません」「A だからといって B わけではない」), A does not lead to B. Keep the whole sentence as ONE main clause, with the negation in it; make no subordinate clause and no skip line for it
- When such a sentence leaves B out because an earlier sentence already said it (「A からです。」), the main clause is the word です written as a reference to B, copied from the text. Example for 「売上が落ちたのは、値段が高いからではありません。雨が続いたからです。」, second sentence:
c2	-	-	1	{です = 売上 が 落ちた}
c3	c2	から	1	(雨 が) 続いた
- Clauses that support their parent only together (each alone is not enough) form an AND: write a line "aN<TAB>PARENT<TAB>CONNECTIVE<TAB>-<TAB>&" (ID a1, a2, ...; BODY is the single character &; ASSERT is -), and give each of its clauses PARENT aN. Their CONNECTIVE is the word joining them (て, し, かつ) or -. Example: in 「検査が終わっていて患者が来院していれば、どこで待ってもよい」 the two conditions form a1 with PARENT c1 and CONNECTIVE れば; 「検査が終わってい」 has PARENT a1 and CONNECTIVE て. An AND can also be the start of a link: cX->cY may be a1->c1. Clauses that each support the parent on their own are separate subordinate clauses, not an AND
- A line "skip<TAB>-<TAB>-<TAB>-<TAB>WORDS" holds words that belong to no claim (discourse markers, the 「〜なのは」 of a cleft sentence)
Rules:
- Cut the text; do not rewrite it. Every word of the text appears exactly once in a BODY, CONNECTIVE or skip line, in the inflected form as written (入れれば -> 入れ + connective れば). Punctuation may be left out.
- One clause per claim. A condition, means or reason that supports a claim is a subordinate clause of it, never folded into the main clause. The main clause is what follows from it. Example: 「A を活かすと B できます」 -> main B, subordinate A with connective と.
- Japanese is head-final: the predicate comes last in BODY.
- A quoted proposition (「...」という命題) stays inside one clause; do not split it into clauses.
- A clause that modifies a noun (連体修飾) has no connective: keep it inside the BODY of its parent as a group. Every subordinate clause line has a connective.
Example for 「ffmpeg を apt で入れれば、依存関係の問題は起きません。」:
c1	-	-	1	((依存関係 の 問題) は) (起き ません)
c2	c1	れば	0.3	(ffmpeg を) (apt で) 入れ'

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" split > "$tmp_dir/paras.jsonl"
total="$(wc -l < "$tmp_dir/paras.jsonl")"
if [ "$total" -eq 0 ]; then
  echo "$(now) $BASENAME: the document has no paragraphs. Next: check the input." >&2
  exit 1
fi
# 指示先の検査に使う文書全体(段落の外を指すこともある)。LLM には前の段落を文脈として渡す
python3 -c 'import json,sys; print("\n".join(json.loads(l) for l in sys.stdin))' < "$tmp_dir/paras.jsonl" > "$tmp_dir/doc.txt"
: > "$tmp_dir/prev.txt"
# 段落ごとに LLM に渡す(出力が長いと誤りの箇所が増え、やり直しの単位も大きくなる)
n=0
while IFS= read -r para_json; do
  n=$((n + 1))
  para="$(printf '%s' "$para_json" | python3 -c 'import json,sys; print(json.loads(sys.stdin.read()))')"
  ok=""
  printf '%s\n' "$para" > "$tmp_dir/para.txt"
  task="Preceding text (context for references only; write no lines for it):
$(cat "$tmp_dir/prev.txt")

Text to parse:
$para"
  prompt="$task"
  for try in 1 2 3; do
    echo "$(now) $n/$total try $try: asking claude ($model) to read clause structure and word grouping..." >&2
    # --safe-mode: 呼び出し元ディレクトリの CLAUDE.md などを読み込ませない(translate.sh と同じ理由)
    if ! out="$(printf '%s\n' "$prompt" | claude -p --safe-mode --allowedTools "" --model "$model" --system-prompt "$system_prompt" --output-format text)"; then
      echo "$(now) $BASENAME: claude failed. Next: check claude CLI auth/network and retry." >&2
      exit 1
    fi
    # 検査・括弧の補修・S 式の組み立ては Python(決定的)。直せない誤りは次の試行で LLM に見せる
    if printf '%s\n' "$out" | PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" build "$tmp_dir/para.txt" "$tmp_dir/doc.txt" >> "$tmp_dir/docs.sexpr" 2> "$tmp_dir/err.txt"; then
      cat "$tmp_dir/err.txt" >&2
      ok=1
      break
    fi
    cat "$tmp_dir/err.txt" >&2
    prompt="$task

Your previous answer was rejected: $(cat "$tmp_dir/err.txt")
Previous answer:
$out"
  done
  if [ -z "$ok" ]; then
    echo "$(now) $BASENAME: paragraph $n/$total failed 3 times. Next: rerun, or shorten the paragraph." >&2
    exit 1
  fi
  printf '%s\n' "$para" >> "$tmp_dir/prev.txt"
done < "$tmp_dir/paras.jsonl"
PYTHONPATH="$SCRIPT_DIR" python3 "$SCRIPT_DIR/llint_text_tree.py" join < "$tmp_dir/docs.sexpr"
echo "$(now) $BASENAME: done ($total paragraph(s)). Next: pipe into bin/llint_tree_split.sh connectives.tsv" >&2
