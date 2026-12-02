# llint — 論理 Lint の PoC

構想: [命題レベル・アテンションと人間による命題精錬を備えた論理IDEの構想](https://zenn.dev/kisaburo_y/articles/e5834adf138646)（Zenn）  
探索ログ（分岐・選択・棄却）: [survival-strategy の README §8](https://github.com/takamitsu-ishioka/survival-strategy#8-探索ログ)  

## 1. 目的

- 文書を命題グラフにし、世界モデル（.wm）と照合して、飛躍・矛盾・足りない前提を見つける
- 原理: 演繹は厳密に、一致はアバウトに
  1. 選択（どの命題がどれに一致するか）は近似でよい
  2. 適用（照合規則）は決定的に行う
- 人間の判断は重みではなく命題として残す（採用・棄却・修正）

## 2. 部品

すべて stdin から読み、stdout に書く。メッセージは stderr。  
命題の抽出は二通りある。二層方式（2・3）を主に使い、1 は比較用に残す。  

- 二層方式: 命題と命題の間は節の構造で分け（決定的）、命題の中は句構造の木（S 式）で持つ
  - LLM の役目は「構造を読む」ことだけ。命題への分割と関係の型は、表 [connectives.tsv](connectives.tsv)（接続表現 → 関係の型）で決まる

1. [bin/llint_text_parse.sh](bin/llint_text_parse.sh) `<model>`: 文書から命題と関係の候補を直接抽出する（LLM: `claude -p`）。5W1H も付ける
2. [bin/llint_text_tree.sh](bin/llint_text_tree.sh) `<model>`: 文書を節構造と句構造の S 式にする（LLM）。言い直しがあれば最後の正しい版を採る
3. [bin/llint_tree_split.sh](bin/llint_tree_split.sh) `<connectives.tsv>`: S 式を命題と関係に分ける（決定的）。表に無い接続表現は警告する
4. [bin/llint_proposition_edit.sh](bin/llint_proposition_edit.sh): 候補を端末で 1 件ずつ採用・棄却・修正し、確定分だけを出す（人間）
   - 終了コード: 0 = 確定、1 = 中断（出力なし）、2 = 入力の誤り
5. [bin/llint_document_check.sh](bin/llint_document_check.sh) `<wm> <threshold> <text|w5h1|tree> <tsv|json>`: 文書の命題グラフを .wm と照合する（従来アルゴリズム、LLM なし）
   - 一致判定（3 通り）: `text` = 文の文字バイグラムの Jaccard 係数、`w5h1` = 5W1H の欄ごと、`tree` = 句構造の木の述語（右端）と項を内容語で比べる
   - 指摘: `unsupported_inference`（飛躍）、`unverifiable_inference`（検査できない推論）、`contradiction`（矛盾）、`missing_premise`（足りない前提）
   - 置き換え（`tree` のみ）: .wm に「X は Y だ」の形の命題があれば、文書の語 X を Y に置き換えた形も一致の候補にする。使った命題を指摘に書く（1 語・1 段のみ）
   - 指摘の確信度 = 命題の確信度 × 一致度（構想 §4.3）
   - 終了コード: 0 = 指摘なし、1 = 指摘あり、2 = 入力・引数の誤り

```
bin/llint_text_tree.sh sonnet < examples/ffmpeg_doc.md \
  | bin/llint_tree_split.sh connectives.tsv \
  | bin/llint_proposition_edit.sh \
  | bin/llint_document_check.sh examples/software_install.wm.jsonl 0.35 tree tsv
```

## 3. データ形式

JSON Lines。1 行 1 レコード。定義は [bin/llint_records.py](bin/llint_records.py)。  

- `meta`: .wm の名前・提案者・署名者（署名者が null の .wm は、ヒトがまだ認めていない）
- `prop`: 命題（id・文言・確信度。省略可で `w5h1`（5W1H）と `tree`（句構造の S 式））
- `rel`: 命題間の関係（implies・causes・requires・contradicts・instance_of）

## 4. 例

- [examples/software_install.wm.jsonl](examples/software_install.wm.jsonl): ソフトウェアの導入手順の小さな世界モデル（AI が起こした。署名なし）
- [examples/ffmpeg_doc.md](examples/ffmpeg_doc.md): 飛躍を含む文書
- [examples/ffmpeg_doc.props.jsonl](examples/ffmpeg_doc.props.jsonl): その命題グラフ（手書き）。飛躍と足りない前提が見つかる
- [examples/ffmpeg_doc.sexpr](examples/ffmpeg_doc.sexpr): 同じ文書の節構造・句構造（手書き。LLM の出力と比べる基準）
- [examples/ffmpeg_doc_apt.props.jsonl](examples/ffmpeg_doc_apt.props.jsonl): 一致判定の弱点の例（「apt」が「コンテナ」に誤って一致する）

## 5. 分かっている課題

1. 言い換えは、「apt はパッケージマネージャーだ」のような命題を .wm に足せば `tree` で置き換えて拾える。ただし名詞だけ。動詞の言い換え（入れる ≒ インストールする）は拾えず、一致度が低いまま（0.4）
2. 分裂文（「もっと手軽なのは〜ことです」）は述語が「です」になり、`tree` で一致しない
3. `w5h1` では、LLM が「A ならば B」を 1 命題にまとめて飛躍が見えなくなる（二層方式では起きない）
4. .wm に署名がまだ無い
