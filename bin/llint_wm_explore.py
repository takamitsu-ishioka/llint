# 命題グラフをエクスプローラーの形で見せる GUI(Tk。WSLg)。stdin から芯の (GRAPH ...) を 1 つ受けて描く。
# 形(ヒトの決定、2026-12-13):
#   - 左のペイン: 命題の木を縦に並べる(エクスプローラーの左ペイン)。根から IF・NOT などの関係、葉に命題
#   - 右のペイン: 左でクリックしたノードの中身を、ヒトの木の描き方で描く
# ヒトの木の描き方(ヒトが昔作った GUI の記憶):
#   1. 描画領域の全体を 1 つの矩形と見る(根)
#   2. 根は、天辺に張り付いた横長の帯(ラベル)と、その下に左から右へ並ぶ縦長の子の矩形からなる
#   3. 子の矩形の中は、同じ形の再帰
#   4. 矩形(木)を描き終えたあとから、親のラベルの中央の点と子のラベルの中央の点を線分でつなぐ。線は文字の後ろに描く
#   子の矩形の高さは、中の文字列の高さに合わせる(下端まで伸ばさない)。根だけが描画領域の全体
# 葉(語)を左から右へ拾うと、命題の文になる(木の原則)。
# 共有されたノード(木の中に 2 か所以上)は左のペインで ◆ を付け、右のペインの上に出現の数を出す。
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from llint_sexpr import SexprError, children, is_terminal, label
from llint_wm_graph import expand, read_graph

PAD, GAP = 6, 4
SHADES = ["#ffffff", "#f6f8fc", "#eef2f9", "#e6ecf6", "#dfe7f3"]


class Explorer:
    def __init__(self, root, name, by, signed_by, roots, nodes):
        self.nodes, self.name, self.by, self.signed_by = nodes, name, by, signed_by or "なし"
        self.occ = expand(roots, nodes)
        self.by_id = {o["id"]: o for o in self.occ}
        self.parent = {k: o["id"] for o in self.occ for k in o["kids"]}
        self.count = {}
        for o in self.occ[1:]:
            self.count[o["handle"]] = self.count.get(o["handle"], 0) + 1
        root.title(f"{name} — {by}")
        root.geometry("1400x800")
        self.font = tkfont.Font(family="Noto Sans Mono CJK JP", size=11)
        self.big = tkfont.Font(family="Noto Sans Mono CJK JP", size=13)
        self.band_h = self.font.metrics("linespace") + 2 * PAD
        ttk.Style().configure("Treeview", font=self.font, rowheight=self.font.metrics("linespace") + 8)

        panes = ttk.PanedWindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left = ttk.Frame(panes)
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse")
        ys = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ys.pack(side="right", fill="y")
        panes.add(left, weight=1)

        right = ttk.Frame(panes)
        self.info = tk.Label(right, anchor="w", justify="left", font=self.big, background="white", padx=12, pady=8,
                             wraplength=900)
        self.info.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.c = tk.Canvas(right, background="white", highlightthickness=0)
        xs = ttk.Scrollbar(right, orient="horizontal", command=self.c.xview)
        ys2 = ttk.Scrollbar(right, orient="vertical", command=self.c.yview)
        self.c.configure(xscrollcommand=xs.set, yscrollcommand=ys2.set)
        self.c.grid(row=1, column=0, sticky="nsew")
        ys2.grid(row=1, column=1, sticky="ns")
        xs.grid(row=2, column=0, sticky="ew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        panes.add(right, weight=2)

        self.tree.insert("", "end", iid="o0", text=name, open=True)
        for o in self.occ[1:]:
            self.tree.insert(self.parent[o["id"]], "end", iid=o["id"], text=self.row_text(o), open=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.c.bind("<Configure>", lambda _e: self.redraw())
        self.current = None
        self.info.configure(text=f"{name}（提案者: {by}、署名者: {self.signed_by}）\n左の木でノードをクリックすると、ここに中身が出ます。"
                                 "◆ は木の中の 2 か所以上に出るノード。")

    # 左のペイン
    def row_text(self, o):
        n = self.nodes[o["handle"]]
        mark = "◆ " if self.count[o["handle"]] > 1 else ""
        if n["kind"] == "PROP":
            deg = "" if n["degree"] == "1" else f"  [{n['degree']}]"
            return f"{mark}{n['text']}{deg}"
        return f"{mark}{n['kind']}"

    def on_select(self, _ev):
        sel = self.tree.selection()
        if not sel:
            return
        oid = sel[0]
        if oid == "o0":
            self.current = None
            self.c.delete("all")
            return
        h = self.by_id[oid]["handle"]
        n = self.nodes[h]
        where = f"ハンドル {h}・木の中に {self.count[h]} か所"
        if n["kind"] == "PROP":
            self.info.configure(text=f"{n['text']}\n主張の度合い {n['degree']}・{where}")
        else:
            self.info.configure(text=f"{self.reading(oid)}\n{n['kind']}・{where}")
        self.current = self.as_tree(oid)
        self.redraw()

    def reading(self, oid):
        """関係を、子を読み下した文にする。"""
        o = self.by_id[oid]
        n = self.nodes[o["handle"]]
        if n["kind"] == "PROP":
            return f"「{n['text']}」"
        k = [self.reading(x) for x in o["kids"]]
        if n["kind"] == "IF":
            return f"{k[0]} が {k[1]} を支える"
        if n["kind"] == "NOT":
            return f"{k[0]} ではない"
        joint = {"AND": " かつ ", "OR": " または ", "XOR": " のどちらか一方だけ "}[n["kind"]]
        return "(" + joint.join(k) + ")"

    def as_tree(self, oid):
        """右のペインで描く木: (ラベル, 子のリスト)。関係はその名前、命題は PROP と語のまとまりの木。"""
        o = self.by_id[oid]
        n = self.nodes[o["handle"]]
        if n["kind"] == "PROP":
            lab = "PROP" if n["degree"] == "1" else f"PROP [{n['degree']}]"
            return (lab, [self.word_tree(n["tree"])])
        return (n["kind"], [self.as_tree(k) for k in o["kids"]])

    def word_tree(self, t):
        if is_terminal(t):
            return (t[0], [])
        return (label(t), [self.word_tree(c) for c in children(t)])

    # 右のペイン: ヒトの木の描き方
    def need(self, node):
        """矩形に要る最小の幅と高さ。"""
        lab, kids = node
        lw = self.font.measure(lab) + 2 * PAD
        if not kids:
            return lw, self.band_h
        sizes = [self.need(k) for k in kids]
        return (max(lw, sum(s[0] for s in sizes) + GAP * (len(sizes) - 1) + 2 * PAD),
                self.band_h + max(s[1] for s in sizes) + PAD)

    def redraw(self):
        self.c.delete("all")
        if self.current is None:
            return
        need_w, need_h = self.need(self.current)
        # 1. 描画領域の全体を根の矩形にする(足りなければスクロール)
        w = max(need_w, self.c.winfo_width() - 1)
        h = max(need_h, self.c.winfo_height() - 1)
        labels, self.label_items = [], []
        self.box(self.current, 0, 0, w, h, 0, labels)
        # 4. 描き終えたあとから、親のラベルの中央と子のラベルの中央を線分でつなぐ
        for parent_pt, child_pt in labels:
            self.c.create_line(*parent_pt, *child_pt, fill="#c62828", width=1.2, tags="link")
        # 線は文字の後ろ: 文字の下地を線の上に敷いてから、文字を上に出す
        for item, shade in self.label_items:
            x1, y1, x2, y2 = self.c.bbox(item)
            self.c.create_rectangle(x1 - 2, y1, x2 + 2, y2, fill=shade, outline="", tags="label_bg")
        self.c.tag_raise("label")
        self.c.configure(scrollregion=(0, 0, w, h))

    def box(self, node, x, y, w, h, depth, labels, parent_pt=None):
        """2・3. 天辺に横長の帯(ラベル)、その下に子の縦長の矩形を左から右へ。子の中は再帰。"""
        lab, kids = node
        shade = SHADES[min(depth, len(SHADES) - 1)]
        self.c.create_rectangle(x, y, x + w, y + h, fill=shade, outline="#9aa7bd")
        pt = (x + w / 2, y + self.band_h / 2)
        self.label_items.append((self.c.create_text(*pt, text=lab, font=self.font, tags="label"), shade))
        if parent_pt:
            labels.append((parent_pt, pt))
        if not kids:
            return
        sizes = [self.need(k)[0] for k in kids]
        inner = w - 2 * PAD - GAP * (len(kids) - 1)
        total = sum(sizes)
        cx, cy = x + PAD, y + self.band_h
        for k, kw in zip(kids, sizes):
            ww = inner * kw / total
            self.box(k, cx, cy, ww, self.need(k)[1], depth + 1, labels, pt)
            cx += ww + GAP


def main():
    src = sys.stdin.read()
    try:
        name, by, signed_by, roots, nodes = read_graph(src)
    except SexprError as e:
        raise SystemExit(f"llint_wm_explore: cannot read the graph: {e}")
    print(f"llint_wm_explore: {len(nodes)} nodes. Click a node on the left; close the window to finish.",
          file=sys.stderr)
    root = tk.Tk()
    Explorer(root, name, by, signed_by, roots, nodes)
    root.mainloop()


if __name__ == "__main__":
    main()
