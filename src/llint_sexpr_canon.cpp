// S 式を読み、ハッシュコンシングしたセルから書き戻す（C++ の芯の最初の一歩）。
// 入力: S 式の並び（stdin）。出力: 同じ S 式を bin/llint_sexpr.py の pretty と同じ整形で（stdout）
// stderr: 木の数、cons を頼まれた回数、作ったセルの数（差が共有で節約した数）
// 終了コード: 0 = 成功、2 = 入力の誤り
#include <iostream>
#include <iterator>
#include <string>

#include "sexpr.hpp"

int main(int argc, char**) {
    const char* name = "llint_sexpr_canon";
    if (argc != 1) {
        std::cerr << name << ": Too many arguments\n";
        return 2;
    }
    std::string src((std::istreambuf_iterator<char>(std::cin)), std::istreambuf_iterator<char>());
    llint::Heap heap;
    try {
        auto trees = llint::parse_all(heap, src);
        for (std::size_t i = 0; i < trees.size(); ++i) std::cout << llint::pretty(trees[i]) << "\n";
        std::cerr << name << ": trees=" << trees.size() << " cons_requested=" << heap.cons_requested()
                  << " cons_created=" << heap.cons_created()
                  << " shared=" << heap.cons_requested() - heap.cons_created() << "\n";
    } catch (const llint::SexprError& e) {
        std::cerr << name << ": " << e.what() << "\n";
        std::cerr << "Next: fix the S-expression and run again\n";
        return 2;
    }
    return 0;
}
