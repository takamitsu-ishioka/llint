# llint_review.sh から呼ぶ。説明はそちらに書く。
import json, os, secrets, shutil, subprocess, sys, threading, time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import llint_review_lib as lib

log_path, signer, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
doc = json.load(sys.stdin)
for pid in [i for s in doc["sections"] for i in s["ids"]]:
    if pid not in doc["props"]:
        sys.exit(f"llint_review: section lists an unknown id: {pid}. Next: fix the input")
st = lib.statuses(doc, lib.load_log(log_path))
pending = [pid for pid in doc["props"] if st[pid][0] != "ok"]
if not pending:
    print("llint_review: every proposition is already accepted. Nothing to ask.", file=sys.stderr)
    sys.exit(0)

JST = timezone(timedelta(hours=9))
token = secrets.token_urlsafe(16)
session, lock, done = [], threading.Lock(), threading.Event()
result = {"code": 1}
closed_at = [None]
data = dict(doc, signer=signer, token=token,
            status={pid: s[0] for pid, s in st.items()},
            prev={pid: s[1] for pid, s in st.items() if s[1]})
page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "llint_review.html"), encoding="utf-8").read()
page = page.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")).encode("utf-8")


def answer(req):
    pid, a = req.get("id"), req.get("answer")
    if pid not in pending:
        return 400, "not a proposition to ask"
    if a not in ("ok", "fix", "later", "none"):
        return 400, "unknown answer"
    text = doc["props"][pid]["text"]
    new = (req.get("new_text") or "").strip()
    if a == "fix" and (not new or new == text):
        return 400, "a fix needs a new text that differs"
    rec = {"ts": datetime.now(JST).isoformat(timespec="seconds"), "signer": signer, "doc": doc.get("title", ""),
           "id": pid, "sha256": lib.sha(text), "text": text, "answer": a}
    if a in ("fix", "none") and new:
        rec["new_text"] = new
    with lock:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        session.append(rec)
    return 200, "ok"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        closed_at[0] = None
        if self.path == "/?t=" + token:
            self.reply(200, page, "text/html; charset=utf-8")
        else:
            self.reply(404, {"error": "not found"})

    def do_POST(self):
        closed_at[0] = None
        n = int(self.headers.get("Content-Length") or 0)
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self.reply(400, {"error": "bad json"})
        if req.get("t") != token:
            return self.reply(403, {"error": "bad token"})
        if self.path == "/answer":
            code, msg = answer(req)
            return self.reply(code, {"result": msg})
        if self.path in ("/finish", "/abort"):
            answered = {r["id"] for r in session}
            result["code"] = 0 if self.path == "/finish" and set(pending) <= answered else 1
            self.reply(200, {"result": "bye"})
            done.set()
            return
        if self.path == "/closed":
            closed_at[0] = time.time()
            return self.reply(200, {"result": "noted"})
        self.reply(404, {"error": "not found"})


srv = ThreadingHTTPServer(("127.0.0.1", port), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/?t={token}"
print(f"llint_review: {len(pending)} of {len(doc['props'])} to ask. Open: {url}", file=sys.stderr)
opener = shutil.which("chrome.sh") or shutil.which("browser.sh")   # browser.sh は JibunDev の道具
if opener:
    subprocess.run([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
while not done.wait(1):
    if closed_at[0] and time.time() - closed_at[0] > 10:   # 画面を閉じて 10 秒戻らなければ、終えたとみなす
        if set(pending) <= {r["id"] for r in session}:          # 全部に答えた後なら、途中ではない
            result["code"] = 0
        break
srv.shutdown()
for r in session:
    print(json.dumps(r, ensure_ascii=False))
answered = {r["id"] for r in session}
left = len([p for p in pending if p not in answered])
if result["code"] == 0:
    print(f"llint_review: answered all {len(pending)}. Next: apply the fixes, then check with llint_review_status.sh", file=sys.stderr)
else:
    print(f"llint_review: stopped; {left} left. Next: run the same command again to continue", file=sys.stderr)
sys.exit(result["code"])
