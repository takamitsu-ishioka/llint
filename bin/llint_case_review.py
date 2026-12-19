# llint_case_review.sh から呼ぶ。説明はそちらに書く。
import json, os, secrets, shutil, subprocess, sys, threading, time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import llint_case_lib as lib
from llint_review_lib import load_log

cases_path, log_path, signer, port = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
try:
    cases = {lib.case_id(c): c for c in load_log(cases_path)}   # 同じ件は 1 つにまとめる
    settled = lib.alive(load_log(log_path))
except (OSError, ValueError, KeyError, TypeError) as ex:
    print(f"llint_case_review: broken record: {ex!r}. Next: fix the file and rerun", file=sys.stderr)
    sys.exit(2)
pending = [i for i in cases if i not in settled]
if not pending:
    print("llint_case_review: every case is already settled. Nothing to ask.", file=sys.stderr)
    sys.exit(0)

token = secrets.token_urlsafe(16)
answered, lock, done, closed_at = {}, threading.Lock(), threading.Event(), [None]
readings = {}
for r in settled.values():
    if r.get("reading"): readings.setdefault(r["rule"], []).append([r["verdict"], r["reading"]])
data = {"token": token, "signer": signer, "readings": readings,
        "cases": [{"id": i, **{k: cases[i][k] for k in ("question", "answer", "rule")}} for i in pending]}   # models と verdict は渡さない
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "llint_case_review.html"), encoding="utf-8") as f:
    page = f.read().replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")).encode("utf-8")


def answer(req):
    i, v, reading, wish = req.get("id"), req.get("verdict"), req.get("reading", ""), req.get("wish", "")
    if i not in pending or v not in ("breaks", "fine", "unsure", "none") or not isinstance(reading, str) or not isinstance(wish, str) or (wish.strip() and v != "none"):
        return 400
    c = cases[i]
    rec = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "signer": signer, "case": i, "rule": c["rule"], "verdict": v,
           "reading": " ".join(reading.split()), **({"wish": " ".join(wish.split())} if wish.strip() else {}), "question": c["question"], "answer": c["answer"], "models": c.get("models", [])}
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
print(f"llint_case_review: {len(pending)} of {len(cases)} cases to ask. Open: {url}", file=sys.stderr)
opener = shutil.which("chrome.sh") or shutil.which("browser.sh")   # browser.sh は JibunDev の道具
if opener:
    subprocess.run([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
while not done.wait(1):
    if closed_at[0] and time.time() - closed_at[0] > 10: break   # 画面を閉じて 10 秒戻らなければ、やめたとみなす
srv.shutdown()
left = len(pending) - len(answered)
wishes = sum("wish" in r for r in answered.values())
read = sum(bool(r["reading"]) and r["verdict"] in ("breaks", "fine") for r in answered.values())
print(f"llint_case_review: {len(answered)} answered, {left} left, {read} with a reading, {wishes} with a wish. Next: "
      + ("run the same command again to continue" if left else "build the precedents with llint_precedent_build.sh, then issue the copy again" if read else "use the wishes to fix the constitution or the instructions" if wishes else "nothing; no reading was written"), file=sys.stderr)
sys.exit(1 if left else 0)
