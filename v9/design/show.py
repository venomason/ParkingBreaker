"""Serve only fictional offline previews on loopback."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DEMO = Path(__file__).resolve().parents[2] / "docs/v9/FRONTEND-COMPARISON.html"


class Preview(BaseHTTPRequestHandler):
    def do_GET(self):
        page = {"/": DEMO, "/scan/": DEMO.with_name("TICKET-SCAN.html")}.get(self.path)
        if page is None:
            return self.send_error(404)
        data = page.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8808), Preview).serve_forever()
