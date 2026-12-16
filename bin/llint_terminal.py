# 端末(/dev/tty)との対話。stdin・stdout がパイプでも使える。llint_*_confirm.py などから import する。
# 1 行の入力は readline で受ける。Backspace・矢印キー・全角文字の削除が効く。
import os
import sys


def open_terminal():
    """(say, ask) を返す。say(文) は端末に書く。ask(促し) は 1 行を受け取る(Ctrl+D は EOFError)。端末が無ければ OSError。
    stdin を読み終えてから呼ぶこと(以後、stdin は端末になる)。"""
    tty = os.open("/dev/tty", os.O_RDWR)
    import readline
    readline.parse_and_bind("set enable-bracketed-paste off")
    readline.set_auto_history(False)
    os.dup2(tty, 0)
    sys.stdin = open(0, encoding="utf-8", closefd=False)

    def say(s):
        data = s.encode("utf-8")
        while data:
            data = data[os.write(tty, data):]

    def ask(prompt):
        # input() が readline を使うのは、stdout も端末のときだけ。その間だけ差し替え、パイプへの出力は汚さない
        sys.stdout.flush()
        out = os.dup(1)
        os.dup2(tty, 1)
        try:
            return input(prompt).strip()
        finally:
            sys.stdout.flush()
            os.dup2(out, 1)
            os.close(out)
    return say, ask
