# C++ の芯をビルドする。生成物は _build/（git の管理外。消しても make で戻る）
CXX      := g++
CXXFLAGS := -std=c++20 -O2 -Wall -Wextra -Wpedantic
BUILD    := _build

all: $(BUILD)/llint_sexpr_canon

$(BUILD)/llint_sexpr_canon: src/llint_sexpr_canon.cpp src/sexpr.cpp src/sexpr.hpp | $(BUILD)
	$(CXX) $(CXXFLAGS) -o $@ src/llint_sexpr_canon.cpp src/sexpr.cpp

$(BUILD):
	mkdir -p $@

clean:
	rm -rf $(BUILD)

.PHONY: all clean
