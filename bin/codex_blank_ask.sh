#!/bin/bash
# 問い(stdin)を、AGENTS.md も設定も読まない白紙の Codex に 1 回だけ渡し、最後の答えを stdout に出す。問いは OpenAI に送られる。
# Codex には AGENTS.md を読まずに起動する選択肢が見つからないので、この呼び出しの中だけ空に見せる。元のファイルは変えない。
set -euo pipefail

BASENAME="$(basename "$0")"
if [ "$#" -ne 2 ] || [ -t 0 ]; then
  {
    echo "$BASENAME: Wrong number of arguments, or no stdin"
    echo "usage: $BASENAME <model> <effort> < question.txt > answer.txt"
    echo "example: $BASENAME gpt-6-sol medium < question.txt"
    echo
    awk 'NR>1 && /^#/{sub(/^# ?/,""); print; next} NR>1{exit}' "$0"
  } >&2
  exit 2
fi
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cat > "$work/question"
mkdir "$work/empty"
# shellcheck disable=SC2016
if ! unshare -rm bash -euc '
  f="$(readlink -f "${CODEX_HOME:-$HOME/.codex}/AGENTS.md" || true)"
  if [ -n "$f" ] && [ -f "$f" ]; then mount --bind /dev/null "$f"; fi
  cd "$1/empty"
  timeout 300 codex exec --skip-git-repo-check --ephemeral --ignore-user-config -s read-only \
    -m "$2" -c "model_reasoning_effort=$3" -o "$1/answer" - < "$1/question" > "$1/log" 2>&1
' _ "$work" "$1" "$2"; then
  echo "$BASENAME: codex failed. Next: check codex login, the model name, and the usage limit." >&2
  tail -n 5 "$work/log" >&2 || true
  exit 1
fi
cat "$work/answer"
