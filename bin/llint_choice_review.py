# llint_choice_review.sh から呼ぶ。説明はそちらに書く。
import json, os, secrets, shutil, subprocess, sys, threading, time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log_path, signer, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
try:
    doc = json.load(sys.stdin)
    items = {c["id"]: {k: c[k] for k in ("id", "place", "before", "mine", "theirs")} for c in doc["items"]}
except (ValueError, KeyError, TypeError) as ex:
    print(f"llint_choice_review: broken input: {ex!r}. Next: fix it and rerun", file=sys.stderr)
    sys.exit(2)
if not items:
    print("llint_choice_review: nothing to choose.", file=sys.stderr)
    sys.exit(0)
token = secrets.token_urlsafe(16)
answered, lock, done, closed_at = {}, threading.Lock(), threading.Event(), [None]
data = {"token": token, "signer": signer, "title": doc.get("title", ""), "items": list(items.values())}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "llint_choice_review.html"), encoding="utf-8") as f:
    page = f.read().replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")).encode("utf-8")


def answer(req):
    i, ch, text = req.get("id"), req.get("choice"), req.get("text", "")
    if i not in items or ch not in ("mine", "theirs", "own", "later", "none") or not isinstance(text, str):
        return 400
    text = " ".join(text.split())   # 一覧は 1 行 1 命題なので、改行とタブは空白にする
    if (ch == "own") != bool(text):
        return 400
    rec = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "signer": signer, "choice": ch, **({"text": text} if text else {}), **items[i]}
    with lock:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        answered[i] = rec
    return 200


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body=b"{}", ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        closed_at[0] = None
        self.reply(200, page, "text/html") if self.path == "/?t=" + token else self.reply(404)

    def do_POST(self):
        closed_at[0] = None
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            if req.get("t") != token: return self.reply(403)
        except (ValueError, AttributeError):
            return self.reply(400)
        if self.path == "/answer": return self.reply(answer(req))
        if self.path == "/closed": closed_at[0] = time.time()
        self.reply(200)
        if self.path == "/finish": done.set()


srv = ThreadingHTTPServer(("127.0.0.1", port), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/?t={token}"
print(f"llint_choice_review: {len(items)} to choose. Open: {url}", file=sys.stderr)
opener = shutil.which("chrome.sh") or shutil.which("browser.sh")   # browser.sh は JibunDev の道具
if opener:
    subprocess.run([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
while not done.wait(1):
    if closed_at[0] and time.time() - closed_at[0] > 10: break   # 画面を閉じて 10 秒戻らなければ、やめたとみなす
srv.shutdown()
for r in answered.values():
    print(json.dumps(r, ensure_ascii=False))
left = len(items) - len(answered)
print(f"llint_choice_review: {len(answered)} answered, {left} left. Next: " + ("run the same command again to continue" if left else "apply the answers"), file=sys.stderr)
sys.exit(1 if left else 0)
