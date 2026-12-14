import os, base64, posixpath
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")
TYPES = {".html": "text/html; charset=utf-8", ".mp4": "video/mp4", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
FILES = {}
for d, _, names in os.walk(ROOT):
    for n in names:
        p = os.path.join(d, n)
        rel = "/" + os.path.relpath(p, ROOT).replace(os.sep, "/")
        data = open(p, "rb").read()
        if rel.endswith(".b64"):
            rel = rel[:-4]; data = base64.b64decode(data)
        FILES[rel] = data

class H(BaseHTTPRequestHandler):
    def _send(self, head):
        path = posixpath.normpath(self.path.split("?", 1)[0].split("#", 1)[0])
        if path in ("/", "/index.html", "/about.html", "."): path = "/index.html"
        data = FILES.get(path)
        if data is None:
            self.send_response(404); self.send_header("Content-Type", "text/plain"); self.send_header("Content-Length", "9"); self.end_headers()
            if not head: self.wfile.write(b"not found")
            return
        ctype = TYPES.get(os.path.splitext(path)[1], "application/octet-stream")
        size = len(data); start, end, status = 0, size - 1, 200
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].split(",")[0].partition("-")
            try:
                if a == "": start = max(0, size - int(b))
                else:
                    start = int(a); end = min(int(b), size - 1) if b else size - 1
                if start > end or start >= size: raise ValueError
                status = 206
            except ValueError:
                self.send_response(416); self.send_header("Content-Range", f"bytes */{size}"); self.end_headers(); return
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-cache" if path == "/index.html" else "public, max-age=86400")
        if status == 206: self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if not head: self.wfile.write(data[start:end + 1])
    def do_GET(self): self._send(False)
    def do_HEAD(self): self._send(True)
    def log_message(self, *a): pass

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1"); port = int(os.environ.get("PORT", 80))
    ThreadingHTTPServer((host, port), H).serve_forever()
