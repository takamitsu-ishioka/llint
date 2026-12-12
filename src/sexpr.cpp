#include "sexpr.hpp"

#include <cstdint>
#include <deque>
#include <functional>
#include <unordered_map>

namespace llint {

namespace {

struct PairHash {
    std::size_t operator()(const std::pair<const Cell*, const Cell*>& p) const {
        auto a = reinterpret_cast<std::uintptr_t>(p.first);
        auto b = reinterpret_cast<std::uintptr_t>(p.second);
        return std::hash<std::uintptr_t>()(a * 1000003u ^ b);
    }
};

}  // namespace

struct Heap::Impl {
    std::deque<Cell> cells;  // deque なのでポインタが動かない
    std::unordered_map<std::string, const Cell*> symbols;
    std::unordered_map<std::string, const Cell*> strings;
    std::unordered_map<std::pair<const Cell*, const Cell*>, const Cell*, PairHash> conses;

    const Cell* make(Cell c) {
        cells.push_back(std::move(c));
        return &cells.back();
    }
};

Heap::Heap() : impl_(new Impl) { nil_ = impl_->make(Cell{Kind::Nil, "", nullptr, nullptr}); }

Heap::~Heap() { delete impl_; }

const Cell* Heap::symbol(const std::string& name) {
    auto it = impl_->symbols.find(name);
    if (it != impl_->symbols.end()) return it->second;
    const Cell* c = impl_->make(Cell{Kind::Symbol, name, nullptr, nullptr});
    impl_->symbols.emplace(name, c);
    return c;
}

const Cell* Heap::string(const std::string& word) {
    auto it = impl_->strings.find(word);
    if (it != impl_->strings.end()) return it->second;
    const Cell* c = impl_->make(Cell{Kind::String, word, nullptr, nullptr});
    impl_->strings.emplace(word, c);
    return c;
}

const Cell* Heap::cons(const Cell* car, const Cell* cdr) {
    ++cons_requested_;
    auto key = std::make_pair(car, cdr);
    auto it = impl_->conses.find(key);
    if (it != impl_->conses.end()) return it->second;
    const Cell* c = impl_->make(Cell{Kind::Cons, "", car, cdr});
    impl_->conses.emplace(key, c);
    ++cons_created_;
    return c;
}

const Cell* Heap::list(const std::vector<const Cell*>& items) {
    const Cell* out = nil_;
    for (auto it = items.rbegin(); it != items.rend(); ++it) out = cons(*it, out);
    return out;
}

bool is_terminal(const Cell* node) { return node->car->kind != Kind::Symbol; }

std::vector<const Cell*> children(const Cell* node) {
    std::vector<const Cell*> out;
    if (is_terminal(node)) return out;
    for (const Cell* p = node->cdr; p->kind == Kind::Cons; p = p->cdr) out.push_back(p->car);
    return out;
}

namespace {

bool is_space(char c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\f' || c == '\v'; }

// 読みかけのリスト。要素と、要素が原子か（ノードの検査に使う）
struct Frame {
    std::vector<const Cell*> items;
};

}  // namespace

std::vector<const Cell*> parse_all(Heap& heap, const std::string& src) {
    std::vector<const Cell*> out;
    std::vector<Frame> stack;
    std::size_t pos = 0, n = src.size();
    auto where = [&](std::size_t p) { return " at " + std::to_string(p); };
    while (true) {
        while (pos < n && is_space(src[pos])) ++pos;
        if (pos >= n) break;
        char c = src[pos];
        if (c == '(') {
            ++pos;
            stack.emplace_back();
            continue;
        }
        if (c == ')') {
            ++pos;
            if (stack.empty()) throw SexprError("unbalanced ')'" + where(pos));
            Frame f = std::move(stack.back());
            stack.pop_back();
            if (f.items.empty()) throw SexprError("empty list" + where(pos));
            if (f.items[0]->kind == Kind::Symbol) {
                for (std::size_t i = 1; i < f.items.size(); ++i)
                    if (f.items[i]->kind != Kind::Cons)
                        throw SexprError("children of (" + f.items[0]->text + " ...) must be nodes" + where(pos));
            } else if (f.items.size() != 1) {
                throw SexprError("a terminal node holds exactly one string" + where(pos));
            }
            const Cell* node = heap.list(f.items);
            (stack.empty() ? out : stack.back().items).push_back(node);
            continue;
        }
        const Cell* atom;
        if (c == '"') {
            std::size_t start = pos++;
            std::string word;
            bool closed = false;
            while (pos < n) {
                char d = src[pos];
                if (d == '\\' && pos + 1 < n) {
                    // bin/llint_sexpr.py と同じく、\" だけを " に戻す。ほかの \x はそのまま残す
                    if (src[pos + 1] == '"') word += '"';
                    else { word += d; word += src[pos + 1]; }
                    pos += 2;
                    continue;
                }
                if (d == '"') { ++pos; closed = true; break; }
                word += d;
                ++pos;
            }
            if (!closed) throw SexprError("unterminated string" + where(start));
            atom = heap.string(word);
        } else {
            std::size_t start = pos;
            while (pos < n && !is_space(src[pos]) && src[pos] != '(' && src[pos] != ')' && src[pos] != '"') ++pos;
            atom = heap.symbol(src.substr(start, pos - start));
        }
        if (stack.empty()) throw SexprError("atom outside a list" + where(pos));
        stack.back().items.push_back(atom);
    }
    if (!stack.empty()) throw SexprError("unbalanced '(' at end of input");
    return out;
}

namespace {

std::string atom_text(const Cell* a) {
    if (a->kind == Kind::Symbol) return a->text;
    std::string s = "\"";
    for (char c : a->text) {
        if (c == '"') s += "\\\"";
        else s += c;
    }
    return s + "\"";
}

}  // namespace

std::string to_string(const Cell* node) {
    std::string s = "(" + atom_text(node->car);
    for (const Cell* p = node->cdr; p->kind == Kind::Cons; p = p->cdr) s += " " + to_string(p->car);
    return s + ")";
}

std::string pretty(const Cell* node, int indent) {
    std::string pad(static_cast<std::size_t>(indent) * 2, ' ');
    auto kids = children(node);
    if (is_terminal(node) || (kids.size() == 1 && is_terminal(kids[0]))) return pad + to_string(node);
    std::string s = pad + "(" + atom_text(node->car);
    for (const Cell* k : kids) s += "\n" + pretty(k, indent + 1);
    return s + "\n" + pad + ")";
}

}  // namespace llint
