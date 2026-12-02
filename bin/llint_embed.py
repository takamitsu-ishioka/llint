# 文の埋め込みベクトル(手元の多言語モデル。外部へ送らない)。llint_document_check.py の matcher embed から使う。
# ライブラリは <repo>/_pylib、モデルは <repo>/_models に置く(どちらも二次情報。initialize.sh で作る)。
# モデルは下の MODEL に固定する(結果を再現できるように。変えるなら探索ログに残す)。
import os
import sys

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "_pylib"))


class Embedder:
    def __init__(self):
        try:
            import numpy as np
            from fastembed import TextEmbedding
        except ImportError:
            print("llint_embed: fastembed is not installed. Next: run ./initialize.sh", file=sys.stderr)
            raise
        self.np = np
        self.model = TextEmbedding(MODEL, cache_dir=os.path.join(REPO, "_models"))
        self.cache = {}

    def vec(self, text):
        if text not in self.cache:
            v = self.np.array(next(iter(self.model.embed([text]))))
            self.cache[text] = v / self.np.linalg.norm(v)
        return self.cache[text]

    def sim(self, a, b):
        return max(0.0, float(self.vec(a) @ self.vec(b)))
