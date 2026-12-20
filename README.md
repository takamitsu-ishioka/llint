# llint — 論理 Lint の PoC

解説（JibunDev の系の地図）: [https://takamitsu-ishioka.github.io/systems/llint.html](https://takamitsu-ishioka.github.io/systems/llint.html)  
構想から PoC まで: [論理 Lint を作ってみたら、設計が変わった](https://zenn.dev/kisaburo_y/articles/llint-design-changed-by-poc)（Zenn、2026-12）  
初期の構想: [命題レベル・アテンションと人間による命題精錬を備えた論理IDEの構想](https://zenn.dev/kisaburo_y/articles/e5834adf138646)（Zenn、2026-10）  
探索ログ（分岐・選択・棄却）: [survival-strategy の README §8](https://github.com/takamitsu-ishioka/survival-strategy#8-探索ログ)  

## 1. 根

### 対象

- 現実の世界について自然言語で書かれた文書（説明・提案・手順など）
- 文書を命題グラフにし、世界モデル（.wm）と照合して、飛躍・矛盾・足りない前提・前提以外の仮定を見つける
- 対象外: 形式体系（数学・形式論理など）の証明。証明支援系（Lean・Coq 等）で厳密に検査できるので、近似の一致判定を持ち込む理由が無い

### 定義

- 命題: 節 1 つ。厳密には定義しない（一致判定はアバウトに行う）
- 世界モデル（.wm）: 命題と命題グラフの集まり。ヒトが署名したものと、署名の無いもの（AI の提案など）がある
- 命題グラフ: 型（supports・and 等）と、順序のある子を持つまとまり。子は命題か命題グラフ。係り受けの木の非終端ノードにあたり、命題は終端ノードにあたる。文書全体も 1 つの命題グラフ（型 doc）
- supports: 因果（ので）と論理的帰結（ならば）を区別しない。両者は矢印の時間軸に対する角度の違いにすぎず、現実に 90°（時間を含まない純粋な論理）の例はほぼ無い（それは対象外の形式体系の中にある）
- 主張の度合い（命題の `conf`、0〜1）: 推論の中で、成り立つものとして置かれているか（1）、仮定として置かれているか（0）。話者の確信度（と思う・らしい）は含めない。推論の正しさに関わらないため
- 根: 文書の中で、他の命題に支えられていない前提（命題か、and のまとまり）
- 命題グラフの再帰構造: 命題グラフ（矢印やまとまり）も、ほかの命題グラフの子になる
  - 矢印を支える: 「検査は短い」が「検査を先に済ませれば、待ちは場所を問わない」という矢印そのものを支える
  - まとまり（and）: 「検査が終わっていて、患者が来院していれば」の 2 つの条件は、そろって 1 つの前提になる。それぞれが単独で支える場合（矢印が 2 本）とは区別する
- 一致: しきい値以上で最も近い命題

### 倫理

- 演繹は厳密に、一致はアバウトに
  1. 選択（どの命題がどれに一致するか）は近似でよい
  2. 適用（照合規則）は決定的に行う
- 判断は LLM、手順（検査・組み立て・比較）はスクリプト。AI の出力を AI に判定させない
- 人間の判断は重みではなく命題として残す（採用・棄却・修正・署名）
- AI の提案（常識など）は、ヒトが署名するまで強い根拠にしない
- 指摘は誤りの断定ではなく、確信度付きの問いとして出す
- 捨てたもの（使わなかった語、補修した括弧）は stderr に残し、ヒトが観測できる状態を保つ

## 2. 準備

`./initialize.sh`（冪等）。一致判定 `embed` 用のライブラリ（fastembed、約 220MB）を `_pylib/` に、多言語モデルを `_models/` に入れる。システムの Python には手を入れない。  

## 3. 部品

すべて stdin から読み、stdout に書く。メッセージは stderr。  
命題の抽出は二通りある。二層方式（2・3）を主に使い、1 は比較用に残す。  

- 二層方式: 命題と命題の間は節の構造で分け（決定的）、命題の中は語のまとまりの木（S 式）で持つ
- S 式の形式（[bin/llint_sexpr.py](bin/llint_sexpr.py)）: ノードは木。終端ノードも木（子が無いだけ）。CAR がシンボルなら非終端ノード、文字列なら終端ノード。品詞のラベルは持たず、構造は入れ子で表す
  ```
  (PHRASE
    ("データ")
    ("の")
    (PHRASE
      ("量")
      ("と")
      ("質")
    )
  )
  ```
- 指示語は `(REF 本文の語 指示先)` で表す。例: `(REF ("これ") (PHRASE ("検査")))`。表層（命題の文）は本文の語のまま、一致判定は指示先に置き換えて行う
  - LLM の役目は「構造を読む」ことだけ。命題への分割と命題グラフの型は、表 [connectives.tsv](connectives.tsv)（接続表現 → 型）で決まる

1. [bin/llint_text_parse.sh](bin/llint_text_parse.sh) `<model>`: 文書から命題と命題グラフの候補を直接抽出する（LLM: `claude -p`）。5W1H も付ける
2. [bin/llint_text_tree.sh](bin/llint_text_tree.sh) `<model>`: 文書を節構造と語のまとまり（入れ子）の S 式にし、pretty print する
   - 判断（語の切り方・語のまとめ方・節の係り先）は LLM、手順（検査・括弧の補修・S 式の組み立て）は Python。LLM は 1 行 1 節で、本文を括弧でまとめて答える
   - 括弧の数え間違いはスクリプトの仕事: 行ごとに、対応の無い `)` は捨て、閉じ忘れは行末で閉じる
   - 節は、節ではなく矢印を支えてもよい（親の列に `c2->c1`）。S 式では矢印の SUB の中に SUB を入れ子にする
   - そろって初めて親を支える節は AND の行（本文 `&`）でまとめる。S 式では `(SUB ("れば") (AND (ITEM ("て") CLAUSE) (ITEM CLAUSE)))`
   - 指示語（これ・この非対称性 等）の指示先は LLM が書き（Attention で読めている）、指示先が文書に本文として現れることを Python が検査する。指示先を読めるよう、前の段落を文脈として添える
   - 語が本文（記号・空白を除く）と一致することを検査する。LLM は本文を切ってまとめるだけで、語を足す・落とす・書き換えることはできない。捨てた語は stderr に出す
   - 段落ごとに渡し、表が検査に通らなければ誤りを添えて 3 回まで試す
3. [bin/llint_tree_split.sh](bin/llint_tree_split.sh) `<connectives.tsv>`: S 式を命題と命題グラフに分ける（決定的）。表に無い接続表現は警告する。文書全体を型 doc の命題グラフ `g0` にする
4. [bin/llint_commonsense_propose.sh](bin/llint_commonsense_propose.sh) `<model> <conf>`: 文書を読むときに読み手が補う常識を LLM に挙げさせ、署名の無い .wm にする（AI の提案）
5. [bin/llint_proposition_edit.sh](bin/llint_proposition_edit.sh): 候補を端末で 1 件ずつ採用・棄却・修正し、確定分だけを出す（人間）
   - 終了コード: 0 = 確定、1 = 中断（出力なし）、2 = 入力の誤り
6. [bin/llint_document_check.sh](bin/llint_document_check.sh) `<wm[,wm...]> <threshold> <text|w5h1|tree|embed> <tsv|json>`: 文書の命題グラフを .wm と照合する（従来アルゴリズム、LLM なし）
   - 一致判定（4 通り）: `text` = 文の文字バイグラムの Jaccard 係数、`w5h1` = 5W1H の欄ごと、`tree` = 木の述語（右端の子）と項を内容語で比べる、`embed` = 文の埋め込みベクトル（手元の多言語 MiniLM。文書を外に送らない）
   - `embed` では、近さは埋め込みで測り（アバウト）、否定・肯定は木の述語から取り出して食い違えば一致させない（厳密）
   - 指摘: `unsupported_inference`（飛躍）、`unverifiable_inference`（検査できない推論）、`contradiction`（矛盾）、`missing_premise`（足りない前提）、`unstated_assumption`（前提以外の仮定: 因果の鎖の根が、ヒトの署名した .wm につながらない）
   - `unstated_assumption`: 根 X の主張の度合いを c として、score = c × gap(X) + (1 − c) × gap(「X ならば Y」)。gap は署名済みの .wm につながれば 0、署名の無い .wm にだけなら 1 − 確信度 × 一致度、どこにもつながらなければ 1
   - .wm はカンマ区切りで複数与えられる（例: ヒトの前提と、AI が提案した常識）
   - 検査は根の命題グラフ（doc）を引数とする再帰関数: 子を先に検査してから、そのグラフの型の規則を当てる（命題には `missing_premise`、supports には推論と `unstated_assumption`、doc には `contradiction`）
   - 矢印が文書の別の命題に支えられていれば、矢印の側はその命題を根として検査する。and の主張の度合いは子の最小、gap は子の最大
   - 意味で検査する版: [bin/llint_meaning_check.sh](bin/llint_meaning_check.sh) `<wm[,wm...]> <model_a> <model_b> <parallel> <times> <work_dir> <tsv|json>`。文の近さでなく、2 つのモデルの判定で飛躍（`leap`）と矛盾（`contradiction`）を挙げる。途中でヒトに聞かない。文は LLM に送られる
     - .wm の矢印は「「A」ならば「B」」という 1 つの前提の文にする。矢印の端の命題は、それ単独では前提にしない（[bin/llint_premises.py](bin/llint_premises.py)）
     - 矛盾は [bin/llint_contradiction_find.sh](bin/llint_contradiction_find.sh) が、文書の命題どうしと、文書と前提の間で探す。仮定と、仮定から導いた結論は比べない
     - 近さで比べる版との違い（記事 082、2026-12-16）: 近さの版は 5 つの推論を「世界モデルに一致する命題が無いので検査できない」とした。意味の版は 6 つの推論を検査し、足りない前提の例も挙げ、近さの版に無い矛盾を 1 件見つけた。58 命題で 2〜3 分かかる
     - 意味の版に無いもの: `missing_premise`（requires の先が文書に無い）と `unstated_assumption`（根が前提につながらない）。これらは近さの版で見る
     - 限界: 半分（4 回中 2 回）という矛盾のしきい値は、上の見本の誤報を見て決めた。ほかの文書ではまだ確かめていない
7. [bin/llint_graph_render.sh](bin/llint_graph_render.sh): 命題グラフ（表）を、人が構造を読むための S 式にする（決定的）。SSoT は表で、S 式は見え方
   ```
   (DOC
     ("g0")
     (SUPPORTS
       ("g3")
       (PROP
         ("d4")
         ("検査の実施時間は短い")
       )
       (SUPPORTS
         ("g2")
         (AND
           ("g1")
           (PROP
             ("d1")
             ("検査が終わっている")
             (CONF ("0.3"))
           )
           (PROP
             ("d2")
             ("患者が来院している")
             (CONF ("0.3"))
           )
         )
         (PROP
           ("d3")
           ("患者はどこで待ってもよい")
         )
       )
     )
   )
   ```
   - 2 回目以降に現れるノードは `(PROP ("d1"))`・`(SUPPORTS ("g1"))` と id だけで書く（同じ命題が複数の矢印に関わる）
   - 置き換え（`tree`・`embed`）: .wm に「X は Y だ」の形の命題があれば、文書の語 X を Y に置き換えた形も一致の候補にする。使った命題を指摘に書く（1 語・1 段のみ）
   - 指摘の確信度 = 命題の確信度 × 一致度（構想 §4.3）
   - 終了コード: 0 = 指摘なし、1 = 指摘あり、2 = 入力・引数の誤り

```
bin/llint_text_tree.sh sonnet < examples/ffmpeg_doc.md \
  | bin/llint_tree_split.sh connectives.tsv \
  | bin/llint_proposition_edit.sh \
  | bin/llint_document_check.sh examples/software_install.wm.jsonl 0.6 embed tsv
```

8. [bin/llint_sexpr_canon.sh](bin/llint_sexpr_canon.sh): S 式を読み、C++ の芯（[src/](src/)）のセルから同じ整形で書き戻す。stderr に、共有で節約したセルの数を出す
   - C++ の芯への移行の最初の一歩（2026-12-12、ヒトの決定）。.wm の SSoT を JSON Lines から S 式にする。プロパティを使わず、意味は位置で決める
   - ハッシュコンシング: 同じ CAR と CDR を持つセルは 1 つしか作らない。同じ中身なら同じポインタで、共有構造は CDR の共有そのもの。ファイルには印を書かない
   - 確かめ方（DJC）: `examples/*.sexpr` で、Python の `llint_sexpr.py` の `pretty` と出力が 1 バイトも違わないこと
9. [bin/llint_wm_serve.sh](bin/llint_wm_serve.sh): 芯の試作（Python。あとで C++ に移す）。命令を 1 行 1 つの S 式で stdin から受け、答えを 1 行 1 つの S 式で stdout に返す。GUI・CLI・AI が同じ入口を使う  
   - 今ある命令: `(LOAD ("path"))` → `(OK ("名前") ("根の数"))`、`(SHOW)` → `(GRAPH ("名前") ("提案者") ("署名者") (ROOTS ("n1") ...) (PROP ("n1") ("度合い") 木) (IF ("n3") ("n1") ("n2")) ...)`  
   - 誤りは `(ERROR ("..."))` を返して続ける。ハンドルはこのプロセスの間だけ有効で、同じ中身のノードは同じハンドルになる  
11. [bin/llint_review.sh](bin/llint_review.sh): 命題の一覧を、エクスプローラーの形の画面（ブラウザー、127.0.0.1 だけ）でヒトに見せ、まだ認めていない命題に「認める・直す・あとで・どれでもない」で答えてもらう。答えは 1 つずつ記録（JSON Lines、追記だけ）に足す。左に節と命題の木（支える理由も開ける）、右に中身と前に認めた文との違い。選ぶ前に AI の推奨は見せない  
    - 1 行ずつの署名: 今の文を認めた記録がある行だけが「認めた」。文を直すと、その行だけが次に聞かれる（2026-12-18、山田の決定。一括で読むのが重かったため）  
    - [bin/llint_review_status.sh](bin/llint_review_status.sh): 記録から命題ごとの状態（ok・changed・new）を出す。試験は [bin/llint_review_test.sh](bin/llint_review_test.sh)  
10. [bin/llint_wm_explore.sh](bin/llint_wm_explore.sh): 命題グラフを見るだけの GUI（Tk。WSLg で Windows の画面に窓を出す）。stdin から `(GRAPH ...)` を受けて描く  
    - 左のペイン: 命題の木を縦に並べる（エクスプローラーの左ペイン）。◆ は木の中の 2 か所以上に出るノード  
    - 右のペイン: クリックしたノードの中身を、ヒトの木の描き方で描く。命題なら語のまとまりの木、関係なら子の命題とその語の木。上に文（関係は読み下した文）・主張の度合い・出現の数  
    - ヒトの木の描き方（ヒトが昔作った GUI の記憶）: (1) 描画領域の全体を根の矩形と見る (2) 根は天辺に張り付いた横長の帯（ラベル）と、その下に左から右へ並ぶ縦長の子の矩形 (3) 子の矩形の中は同じ形の再帰 (4) 描き終えたあとから、親のラベルの中央と子のラベルの中央を線分でつなぐ。線は文字の後ろ。子の矩形の高さは文字列の高さに合わせる  
    - 木の原則（ヒトの決定）: 天辺の中央に根。葉を左から右へ拾うと原文をおおむね復元できる。そのため共有されたノードも出現ごとに描く（[bin/llint_wm_graph.py](bin/llint_wm_graph.py)）  
    - 見た目の細かい調整は後回し  
11. [bin/llint_wm_show.sh](bin/llint_wm_show.sh) `<wm_file>`: 上の 2 つをパイプでつなぐ手順。例: `bin/llint_wm_show.sh examples/software_install.wm`  
   - ビルドは `make`（`initialize.sh` が呼ぶ）。生成物は `_build/`
12. [bin/llint_wm_records.sh](bin/llint_wm_records.sh): 芯の `(GRAPH ...)` を、検査器（6）が読む JSON Lines の .wm に直す（決定的）。移行中のつなぎの部品  
    - `(IF (NOT B) (NOT A))` は requires、`(IF A (NOT B))` は contradicts に戻す。検査器に無い形（`OR`・`XOR`・それ以外の `NOT`）は関係ごと落とし、stderr に警告する  
    - id は `名前:ハンドル`（例 `software_install:n6`）  
13. [bin/llint_wm_check.sh](bin/llint_wm_check.sh) `<wm[,wm...]> <threshold> <text|tree|embed> <tsv|json>`: 文書を S 式の .wm と照合する。9・12・6 をつなぐだけの手順  
    - 例: `bin/llint_wm_check.sh examples/software_install.wm 0.6 embed tsv < examples/ffmpeg_doc.props.jsonl`  
14. [bin/llint_check_compare.sh](bin/llint_check_compare.sh) `<wm.jsonl> <wm> <threshold> <text|tree|embed>`: 同じ文書を新旧 2 形式の .wm で検査し、食い違いだけを出す（DJC）。検査器を C++ に移すときの基準にもなる  
15. [bin/llint_prop_tree.sh](bin/llint_prop_tree.sh) `<model>`: 命題の文（1 行 1 文）を、語のまとまりの木にする。LLM がするのは切ることとまとめることだけで、読み戻して元の文と 1 文字でも違えば捨てる  
16. [bin/llint_wm_sexpr.sh](bin/llint_wm_sexpr.sh) `<trees.tsv>`: JSON Lines の .wm を S 式の .wm にする（決定的。12 の逆向き）。15 の木を使う  
17. [bin/llint_wm_same.sh](bin/llint_wm_same.sh) `<a> <b>`: 2 つの世界モデルが同じ中身かを、id を使わずに比べる（決定的。JSON Lines と S 式のどちらでもよい）  
   - 試験は `bin/llint_wm_sexpr_test.sh`。JibunDev の憲法は 2026-12-20 に S 式が正本になった（形は別。jibundev の `constitution/constitution_source.py`）。文を語に切るのに 15 を使い、8 で読み書きを突き合わせる  

### 3.0 憲法への入口（2026-12-19、山田喜三郎の方針）

ほかの主体は、憲法を直接開かず、LLint を通して受け取る。日々の解釈は各主体（Ghost など）がする。食い違いの決着は LLint がつけ、2 つのモデルで割れたらヒトが決める。  
渡すのは写し（キャッシュ）で、正本は署名した一覧。正本を変えたら発行し直す。  

1. [bin/llint_cache_issue.sh](bin/llint_cache_issue.sh) `<CLAUDE.md> <wm.jsonl> <accept.jsonl> <precedents.jsonl> <model_a> <model_b> <cache_dir>`: 全部の行をヒトが認めているかを確かめ、写しを発行する（決定的）。見出しと例の行には署名が無いので、stderr に並べてヒトに見せる  
2. [bin/llint_cache_check.sh](bin/llint_cache_check.sh) `<cache_dir>`: 写しが発行したときのままかを確かめる（決定的）。正本が新しくなったかは見ない  
3. [bin/llint_answer_check.sh](bin/llint_answer_check.sh) `<cache_dir>`: 答えを憲法と照らす（LLM 2 つ）。2 つとも挙げれば `conflict`、1 つだけなら `split`  
4. [bin/llint_case_review.sh](bin/llint_case_review.sh) `<cases.jsonl> <rulings.jsonl> <signer> <port>`: 食い違いの記録を 1 件ずつ画面で見せ、「この答えは、この行に背いていますか？」とヒトに聞く。「読み方」を 1 行書けば判例になる。「どれでもない」なら「どう答えてほしかったか」も聞き、判例にはせず、憲法や指示を直す材料として残す。どのモデルが指摘したかは、選ぶ前に見せない。試験は [bin/llint_case_review_test.sh](bin/llint_case_review_test.sh)  
5. [bin/llint_precedent_build.sh](bin/llint_precedent_build.sh): ヒトの決定から、判例（憲法の行・背いたか・読み方）だけを取り出す（決定的）。質問と答えの文は入れない。これを 1 に渡して発行し直すと、次から 3 がその読み方に従う  

結果（2026-12-19、Sonnet と Opus で各 1 回、[examples/answer_check_controls.jsonl](examples/answer_check_controls.jsonl)）: 憲法に背いた答え 4 つは、どれも `conflict` で見つけた。背いていないつもりの答え 4 つのうち、3 つは指摘なし。残る 1 つ（g1）には `conflict` が 2 件出た（確かめていない営業日を書いていたので、見本の方の誤りと見る）。1 つ 3〜8 秒。`split` は 1 つの答えに最大 6 件出て、ほとんどが Sonnet だけの指摘だった。見本は AI が作ったもので、数も少ない。  

判例の効き目（同日、試し専用の仮の判例 2 つ、見本 7 つ。判例ありは各 2 回、判例なしは各 1〜2 回）: 「文の下書きを頼まれたときは先に見せてよい」という読み方で、同じ問答でも、初めて見る似た問答でも、毎回出ていた指摘が消えた。同じ行に本当に背いた答え 3 つは、毎回 `conflict` のまま見つけた。見本は AI が作ったもので数も少なく、判例どうしが食い違う場合は試していない。  

### 3.1 試作: 「導けるか」を LLM 2 つに問う（2026-12-16、ヒトの承認）

一致判定 `embed` は近さを測るだけで、前提から導けるかを見ない（§6 の 8）。記事 082 の推論 8 つは、どれも近さ 0.60〜0.72 で、7 つがしきい値 0.6 で前提につながった。そこで、前提の全部と X から Y が導けるかを LLM に問う。検査器とはまだつないでいない。

1. [bin/llint_derivation_questions.sh](bin/llint_derivation_questions.sh) `<wm.jsonl> <doc|controls>`: 問いを作る（決定的）
2. [bin/llint_derivation_ask.sh](bin/llint_derivation_ask.sh) `<model> <parallel>`: 導ける（使った前提）・足りない（足すべき前提）・導けない を答えさせる。1 問 1 回の呼び出し
3. [bin/llint_derivation_ablate.sh](bin/llint_derivation_ablate.sh): 使ったと答えた前提を 1 つずつ抜いた問いを作る（決定的）。2 でもう一度問い、抜いても導けるなら、その前提は飾り
4. [bin/llint_derivation_compare.sh](bin/llint_derivation_compare.sh): 2 つの LLM の答えを突き合わせ、yes・no・split に分ける（決定的）。split はヒトが決める

結果（Sonnet と Opus、各 1 回）: 答えの分かっている対照 [examples/derivation_controls.jsonl](examples/derivation_controls.jsonl) は 8 問とも正解。記事 082 の推論 8 つは、2 つとも「導ける」とは答えなかった（足りない・導けない の内訳は 8 つのうち 2 つで割れた）。対照は AI が作ったやさしいもので、数も少ない。

判定役には OpenAI の Codex も使える（`codex/gpt-6-sol/medium`。[bin/codex_blank_ask.sh](bin/codex_blank_ask.sh) が AGENTS.md を読ませずに呼ぶ）。Sonnet と Opus はどちらも Anthropic 製で、癖が共通のおそれがあるため。結果（2026-12-16、各 3 回）: 対照 8 問は 24 回とも正解。

### 3.1.4 見本の文書で続けて試す（1 コマンド）

```
bin/llint_sample_review.sh consultation_wait kisaburo_y
```

下の 3.1.5 と 3.2 を続けて行う。`q` で中断しても、同じコマンドで続きから始まる。  
最後に、結果の 1 枚（`_review/<name>/report.html`）を [bin/llint_report_build.sh](bin/llint_report_build.sh) が作る。崩れた推論・まだ決まっていない推論・通った推論と、ヒトが答えた事実を載せる。ヒトの答えが入るので git に入れない。  
見本は 2 つ: `consultation_wait`（note の記事 082）、`paper_benefits`（JibunDev の論文の草稿 6.1 節）

### 3.1.5 試作: 読み方をヒトに選んでもらう（2026-12-16、ヒトの承認）

前提を問う前に、文書の読み方が 2 通り以上ある所だけを問う。読み違えたまま前提を問うと、要らない問いが出る。

```
mkdir -p _review
bin/llint_tree_split.sh connectives.tsv < examples/consultation_wait.sonnet.sexpr \
  | bin/llint_source_attach.sh examples/consultation_wait.md > _review/read.jsonl
{ bin/llint_reading_questions.sh opus < _review/read.jsonl; bin/llint_link_propose.sh sonnet opus 2 < _review/read.jsonl; } \
  | bin/llint_reading_confirm.sh _reading_log.jsonl kisaburo_y
bin/llint_reading_apply.sh _reading_log.jsonl kisaburo_y < _review/read.jsonl > _review/chosen.jsonl
```

0. [bin/llint_source_attach.sh](bin/llint_source_attach.sh) `<document.md>`: 命題に、本文の段落を付ける。読み方の質問では初めから、前提の質問では「元の文章を見る」で出す。切り出した文だけでは判断できないことがある
1. [bin/llint_reading_questions.sh](bin/llint_reading_questions.sh) `<model>`: 次の 3 種類を拾う
   - 「A たら B」は、手順か推論か。手順なら前提を問わない
   - 同じ結論に前提が 2 つ付く所は、並列・そろって 1 つ・鎖のどれか
   - 指示語が何を指すか。別のモデルの答えが今の読みと同じなら問わない
   - 接続の言葉が無い推論は、[bin/llint_link_propose.sh](bin/llint_link_propose.sh) `<model_a> <model_b> <times>` が候補を挙げる。すべての命題に、前のどの命題とどういう関係か（だから・なぜなら・手段・順番・言い換え・対比・並列・なし）を答えさせ、答えの 4 分の 3 以上がそろった組だけを、「この文章は、「A」だから「B」と述べていますか？」と聞く
2. [bin/llint_reading_confirm.sh](bin/llint_reading_confirm.sh) `<log.jsonl> <signer>`: はい・いいえ の質問で聞き、ログ（追記専用の一次情報）に残す
   - 論理の構造の名前（並列・鎖など）は選ばせない。「この文章は、「A」だから「B」と述べていますか？」のような質問を最大 4 つ聞けば、答えから読み方が決まる
3. [bin/llint_reading_apply.sh](bin/llint_reading_apply.sh) `<log.jsonl> <signer>`: 選ばれた読み方を命題グラフに当てはめる。決定的

- 指示語は、指す先に置き換えると文が壊れることがあるので、前提を問うときは「この仕組み〔＝…〕が機能する」の形で見せる

### 3.2 試作: 足りない前提をヒトに選んでもらう（2026-12-16、ヒトの承認）

原則: ヒトに正解を書かせるのではなく、AI が選択肢を示し、ヒトが選ぶ。選ばれた前提は署名付きの .wm になり、次の問いから効く。

- [bin/llint_premise_review.sh](bin/llint_premise_review.sh) `<wm.jsonl> <log.jsonl> <signer> <model_a> <model_b> <parallel> <times> <work_dir>`: 下の部品をつなぐ手順。別の端末で動かす
  ```
  bin/llint_premise_review.sh examples/consultation_wait.wm.jsonl _premise_log.jsonl kisaburo_y sonnet opus 8 3 _review < _review/chosen.jsonl
  ```
1. [bin/llint_derivation_repeat.sh](bin/llint_derivation_repeat.sh) `<times>`、[bin/llint_derivation_tally.sh](bin/llint_derivation_tally.sh) `<total>`: 同じ問いを 2 つのモデルに `<times>` 回ずつ聞き、数える。全部が「導ける」の推論だけが通る
2. [bin/llint_premise_screen.sh](bin/llint_premise_screen.sh): 通らなかった推論の候補を、提案したのとは別のモデルでふるいにかける。足しても導けないものは見せない。ヒトの前提を使わずに導けるものには「推論の言い直しかもしれない」と印を付ける
3. [bin/llint_premise_confirm.sh](bin/llint_premise_confirm.sh): 候補を、はい・いいえ で答えられる質問に直して聞く。前提の文を見せて「一般に成り立つか」を判断させると、認知負荷が高いため（例: 「検査の後に残る待ちは診察の待ちだけである」→「病院で検査が終わった後、診察以外のことで待つことはありますか？」）。質問は反例を尋ねる形にそろえ、[bin/llint_premise_question.sh](bin/llint_premise_question.sh) が作る。「いいえ」なら答えたとおりの文を前提として記録する。「はい」なら具体例（会計の順番を待つ、など）を選んでもらって記録し、文章の結論が言いすぎかを聞く。「弱めて書けば言える」を選ぶと、[bin/llint_rewrite_propose.sh](bin/llint_rewrite_propose.sh) が書き方の案（「概ね」を付ける、など）を出し、選んだものを結果の 1 枚に載せる。番号の後ろに言葉を添えると、comment として記録する。「分からない・どちらとも言えない」「元の文章を見る」「あとで」もある
4. [bin/llint_premise_open.sh](bin/llint_premise_open.sh): 通った推論を除く
5. [bin/llint_premise_wm.sh](bin/llint_premise_wm.sh) `<name> <signer>`: ログから、認めた前提だけの .wm（S 式）を作る

6. [bin/llint_premise_retract.sh](bin/llint_premise_retract.sh) `<log.jsonl> <signer>`: 認めた前提を、後から理由を書いて取り消す。.wm から外れ、次から候補にも出ない

- 「はい」の具体例は、ほかの質問を考えるときに LLM に渡す。具体例は判断そのものと同じく、ヒトしか持っていない一次情報である
  - 実例: 「検査の後に残る待ちは診察の待ちだけ」を LLM 2 つが提案・確認し、ヒトも一度認めたが、会計の待ちが抜けていた。理由を渡すと、会計を含む候補が出た
- 「ほかのこと（自分で書く）」に理由や文の切れ端を書いても、[bin/llint_fact_shape.sh](bin/llint_fact_shape.sh) がそれだけで読める事実の文に整え、ヒトが「はい」と答えてから記録する（例: 「そもそもAIの推論は揺れるので。」→「AIの推論は揺れる。」）。元の言葉もログに残す（raw）。整える必要の無い文なら聞かない
- 同じ意味のことは、二度聞かず、二重に記録しない
  - 質問: 前に答えた質問と答えを渡し、同じことを聞くならまだ聞いていない面を探させる。無ければ聞かず、何を省いたかを画面に出す
  - 事実: [bin/llint_premise_same.sh](bin/llint_premise_same.sh) が、言い回しだけが違う前の答えを挙げる。「この 2 つは、同じことを言っていますか？」にヒトが「はい」と答えれば、前の文だけを残す（ログの decision は same）
  - 結果（2026-12-16）: 対照 14 問を 3 回ずつで、Opus は全問正解。食い違いの確認と 1 つの問いにまとめた版では、Opus の食い違いの見落としが 12 回中 2 回から 4 回に増えたので、分けた
- 時間がかかるのは LLM の返事待ちで、Python の処理は 1 回 0.1 秒に満たない。そこで、質問を見せている間に、どう答えた場合の次の質問も作っておき、全推論の問い直し（[bin/llint_premise_judge.sh](bin/llint_premise_judge.sh)）は裏で進める。論文の見本では、答えてから次の画面までが最大 3.6 秒になった（2026-12-16。前の版は 20 秒前後）
- 中断しても、答えは `<work_dir>/cache.jsonl` に残る。再開したとき、同じ問いは LLM に聞き直さない（[bin/llint_derivation_ask_cached.sh](bin/llint_derivation_ask_cached.sh)）。聞き直したいときは消す
- 一次情報はログ（追記専用）。見せた選択肢を、見せた順に全部残す。選ばれなかっただけの候補は、認めなかったことにはしない
- 本文が特定のもの（LLint など）の話なら、その名前のまま聞く。「ふつうの読者が日常の経験で答える質問」とだけ指示していた版では、2 つ目の見本で LLint が「文章チェックのソフト」に置き換わり、答えが本文と関係のない事実になった
- 答えは、その文が事実だという署名になる。いつでも正しいことのように残らないよう、文の頭に「いまの多くの病院では」のような条件を付ける（会計の待ちは、後払いなら無くなる）
- 記録する直前に、前の答えと両立するかを確かめる（[bin/llint_premise_conflict.sh](bin/llint_premise_conflict.sh)）。食い違いそうなら 2 つを並べて「同時に成り立ちますか？」と聞き、どちらを残すかはヒトが決める
  - 結果（2026-12-16）: 答えの分かっている対照 [examples/conflict_controls.jsonl](examples/conflict_controls.jsonl) 8 問を 3 回ずつ。間違った警報は 0 回。見落としは Opus が 2 回、Sonnet が 5 回。そこで 2 つのモデルに 2 回ずつ聞き、1 回でも挙がれば尋ねる
- 1 回の答えで決めてはいけない。関係の無い「空は青い。」を前提に足しても、6 回中 3 回「導ける」と答えた例がある
- LLM を呼ぶ回数は多い。推論 8 つ・`<times>` 3 で、最初の判定とふるいだけで約 80 回。契約の利用上限に注意する

## 4. データ形式

JSON Lines。1 行 1 レコード。定義は [bin/llint_records.py](bin/llint_records.py)。  

- `meta`: .wm の名前・提案者・署名者（署名者が null の .wm は、ヒトがまだ認めていない）
- `prop`: 命題（id・文言・確信度。省略可で `w5h1`（5W1H）と `tree`（語のまとまりの S 式。1 行））
- `prop`（命題）と `graph`（命題グラフ）を型で見分ける。係り受けの木の終端ノードと非終端ノードにあたる
- `graph`: `{"kind":"graph","id":"g1","type":"supports","members":["d1","d2"]}`。子 `members` は命題か命題グラフの id
  - supports・requires・contradicts・instance_of は子が 2 つ（前提側が先）。and は 2 つ以上。doc は文書全体で 0〜1 個
  - doc があれば、すべてのノードが doc から辿れなければならない（孤立は不可）。無ければ、どのグラフの子でもないノードを根とみなす
  - id は命題と命題グラフを通して一意。同じノードが複数のグラフの子になってよい（有向非巡回グラフ）。循環は不可
  - supports は因果（ので）と論理的帰結（ならば）を区別しない。両者は矢印の時間軸に対する角度の違いにすぎず、現実に 90°（時間を含まない純粋な論理）の例はほぼ無い
  - 条件か主張かは、根の命題の `conf`（主張の度合い、0〜1）で表す。度合いは判断なので LLM が節ごとに決める（接続表現の表で決め打ちしない）

### 4.1 S 式の .wm（移行中。2026-12-13 のヒトの決定）

JSON Lines から S 式へ移す。見本は [examples/software_install.wm](examples/software_install.wm)（`software_install.wm.jsonl` を機械的に移したもの）。移行が終わるまで JSON Lines も残す。  

- 形: `(WM ("名前") ("提案者") ("署名者") (DOC 子 ...))`。名前・提案者・署名者は位置で表す（`NAME`・`BY` のような型は付けない）  
- 署名: ファイル全体に 1 つ（2026-12-16 のヒトの決定）。未署名は `("")`。一部だけを認めるときはファイルを分ける。命題ごとの署名は、同じ命題が署名の有無で別のセルになり共有が崩れるので棄却。署名を書くのはヒトだけ  
- 命題: `(PROP (ASSERT ("度合い")) 語のまとまりの木)`。度合いは文字列（`("1")`・`("0.8")`）。原子はシンボルと文字列の 2 種類のまま  
- 関係: `(IF 前提 結論)`（意味は「支える」）・`AND`・`OR`・`NOT`・`XOR`。関係もノードで、線にはラベルもプロパティも持たせない  
  - supports: `(IF A B)`  
  - requires（A には B が要る）: `(IF (NOT B) (NOT A))`  
  - contradicts: `(IF A (NOT B))`  
- id は書かない。同じ命題は同じ文を繰り返し書き、読み込むときのハッシュコンシングで 1 つのセルになる  
- 文言のわずかな違いで別の命題になる。同じ命題と見なすかは別の工程で決める（LLM が候補を出し、ヒトが判断する。未実装）  

芯への命令（GUI・CLI・AI が同じ入口を使う。`LOAD`・`SHOW` だけ試作済み、ほかは案）:  

- 1 行に 1 つの S 式を送り、1 つの S 式で答える。例: `(LINK IF ("n5") ("n7"))` → `(OK ("n13"))`、誤りは `(ERROR ("..."))`  
- 命令の案: `LOAD`・`SHOW`・`ADD`・`LINK`・`REPLACE`・`REMOVE`・`SAVE`  
- ハンドル（`n1` など）はその会話の間だけ有効で、ファイルには書かない（ファイル記述子と同じ扱い）  
- 配置（GUI で並べた位置）は意味ではないので芯は持たない。GUI が別ファイルに置く（案）  
- GUI は WSLg の窓（Tk）で動かし、WSL のファイルを直接読み書きする（見るだけの GUI は試作済み。書き戻しは案）  

## 5. 例

- [examples/software_install.wm.jsonl](examples/software_install.wm.jsonl): ソフトウェアの導入手順の小さな世界モデル（AI が起こした。署名なし）
- [examples/software_install.wm](examples/software_install.wm): 同じものを S 式の .wm に移した見本。同じ命題の繰り返しが共有になり、セル 439 個分が 216 個になる
- [examples/ffmpeg_doc.md](examples/ffmpeg_doc.md): 飛躍を含む文書
- [examples/ffmpeg_doc.props.jsonl](examples/ffmpeg_doc.props.jsonl): その命題グラフ（手書き）。飛躍と足りない前提が見つかる
- [examples/contradiction_doc.props.jsonl](examples/contradiction_doc.props.jsonl): 矛盾を含む文書（手書き）。パッケージマネージャーとコンテナの両方を勧め、依存関係の問題が「起きることがある」と「起きない」を並べる
- [examples/ffmpeg_doc.sexpr](examples/ffmpeg_doc.sexpr): 同じ文書の節構造と語のまとまり（手書きを新形式に変換。LLM の出力と比べる基準）
- [examples/consultation_wait.md](examples/consultation_wait.md): note 記事「[いくつかの命題から導く「診察待ち苦痛ゼロ」の仕組み](https://note.com/kisaburo_y/n/n3b5cb4ece2ff)」の Claude の回答部分
- [examples/consultation_wait.wm.jsonl](examples/consultation_wait.wm.jsonl): 同じ記事でヒトが与えた 6 つの前提（ヒトの署名あり。命題グラフは無い）
- [examples/consultation_wait.wm](examples/consultation_wait.wm): 同じものを S 式の .wm に移したもの（ヒトの署名も引き継いだ）
- [examples/consultation_wait.commonsense.wm.jsonl](examples/consultation_wait.commonsense.wm.jsonl): 同じ記事を読むときの常識（Sonnet の提案。署名なし）
- [examples/consultation_wait.sonnet.sexpr](examples/consultation_wait.sonnet.sexpr): その回答を Sonnet で S 式にした記録（LLM の出力は毎回変わるので、比べるために残す。前の版の出力は git の履歴にある）
- [examples/ffmpeg_doc_apt.props.jsonl](examples/ffmpeg_doc_apt.props.jsonl): 一致判定の弱点の例（「apt」が「コンテナ」に誤って一致する）

## 6. 分かっている課題

1. 言い換え: `embed` で動詞（入れる ≒ インストールする）も拾える。`tree` は「X は Y だ」の命題を足した名詞だけ
2. 分裂文（「もっと手軽なのは〜ことです」）は `tree` では一致しない（`embed` では 0.72 で一致）
3. `embed` は様相を区別しない（「起きる」と「起きることがある」が 0.98）。否定以外の厳密化は未着手
4. `embed` はモデルの読み込みに約 2 秒・約 680MB を使う
5. `w5h1` では、LLM が「A ならば B」を 1 命題にまとめて飛躍が見えなくなる（二層方式では起きない）
6. software_install.wm に署名がまだ無い
7. 記事 082 で見えた課題:
   - LLM が従属節と主節の向きを取り違える（「X であれば Y」の X を結論側に置く等）。誤った向きがそのまま「飛躍」として出る
   - S 式を直接書かせていた版では、LLM が本文に無い語を足していた（例「診察待ちの辛さは重なるから」）。本文との照合で防いだ
   - 照合のため語は書かれた形のまま（「入れれば」→「入れ」＋「れば」）。原形にしないので `tree` の一致が落ちうる。接続表現の欄に内容語が入ることがある（「通知 を 待つ 60分 と」）
   - 表に無い接続表現が多い（と・ことで・によって・からです・以上 等）。どれを表に足すかはヒトの判断
   - `embed` のしきい値 0.6 は ffmpeg の例では良いが、同じ話題の文どうしが 0.6〜0.7 になる文書では誤一致する
   - 前提だけの .wm（命題グラフなし）では、推論はほぼ全部「検査できない」か「飛躍」になる。「前提以外に何を使ったか」は `unstated_assumption` で見る
8. `unstated_assumption` の「X ならば Y」の側は、前提から導けるかを問うべきだが、埋め込みの近さは話題の近さで、導けるか（含意）ではない。同じ話題の長い文はどれも 0.6〜0.7 で前提に一致し、ほぼ全部「つながる」になる
9. 接続の言葉が無い推論は、2 つのモデルの答えがそろったものだけを聞く。そろわなかった組の数は stderr に出るが、中身は見せない。段落をまたぐ推論は拾えない
