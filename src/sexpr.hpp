// LLint の芯: S 式のセル、ハッシュコンシング、reader、printer。
// 形式（ヒトが決めた。bin/llint_sexpr.py と同じ文法）:
//   - 原子は 2 種類だけ: シンボル（裸で書く）と文字列（語。"..." で書く）
//   - CAR がシンボルなら非終端ノード: (PHRASE 子 ...)。子はノード
//   - CAR が文字列なら終端ノード: ("データ")。文字列を 1 つだけ持つ
//   - プロパティ（キーと値）は持たない。意味は位置で決まる
// ハッシュコンシング（ヒトの決定、2026-12-12）:
//   - 同じ CAR と CDR を持つセルは 1 つしか作らない。同じ中身なら同じポインタ
//   - 共有構造は CDR の共有そのもの。ファイルには印を書かず、読み込むときに共有になる
//   - セルは書き換えない（不変）。直すときは新しいセルを作る
#pragma once

#include <cstddef>
#include <stdexcept>
#include <string>
#include <vector>

namespace llint {

enum class Kind { Nil, Symbol, String, Cons };

struct Cell {
    Kind kind;
    std::string text;           // Symbol・String の名前・語
    const Cell* car = nullptr;  // Cons のみ
    const Cell* cdr = nullptr;  // Cons のみ
};

class SexprError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

// セルの置き場。セルはここでしか作れない。
class Heap {
public:
    Heap();
    ~Heap();
    Heap(const Heap&) = delete;
    Heap& operator=(const Heap&) = delete;

    const Cell* nil() const { return nil_; }
    const Cell* symbol(const std::string& name);
    const Cell* string(const std::string& word);
    const Cell* cons(const Cell* car, const Cell* cdr);
    const Cell* list(const std::vector<const Cell*>& items);

    // 統計: cons を頼まれた回数と、実際に作ったセルの数。差が共有で節約した数
    std::size_t cons_requested() const { return cons_requested_; }
    std::size_t cons_created() const { return cons_created_; }

private:
    struct Impl;
    Impl* impl_;
    const Cell* nil_;
    std::size_t cons_requested_ = 0;
    std::size_t cons_created_ = 0;
};

// 木の操作（リストとしてのノード）
bool is_terminal(const Cell* node);
std::vector<const Cell*> children(const Cell* node);

// reader: S 式の並びを読み、木のリストを返す。誤りは SexprError
std::vector<const Cell*> parse_all(Heap& heap, const std::string& src);

// printer: bin/llint_sexpr.py の to_string・pretty と同じ出力
std::string to_string(const Cell* node);
std::string pretty(const Cell* node, int indent = 0);

}  // namespace llint
