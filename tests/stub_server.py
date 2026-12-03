"""Tiny MICP stub for tests. Standard library only."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "test-secret-token-7f3a9c"

CATALOGUE = {
    "micp": "0.3",
    "integrations": [
        {
            "integration": "clock",
            "description": "Tell the time in a city.",
            "accounts": [{"account": "lisboa", "methods": 1}],
        },
        {
            "integration": "gmail",
            "description": "Send and read mail through a Google account.",
            "accounts": [{"account": "elizeu", "methods": 2}, {"account": "support", "methods": 3}],
        },
    ],
}

CATALOGUE_TEXT = (
    "clock   Tell the time in a city.                       [lisboa:1]\n"
    "gmail   Send and read mail through a Google account.   [elizeu:2 support:3]\n"
)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status, body, content_type="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authorised(self):
        self.server.requests.append((self.command, self.path))
        if self.headers.get("Authorization") != "Bearer " + TOKEN:
            self._send(401, {"ok": False, "error": "unauthorized"})
            return False
        return True

    def do_GET(self):
        if not self._authorised():
            return
        if self.path == "/v1/discovery/integrations":
            self._send(200, CATALOGUE)
        elif self.path == "/v1/discovery/integrations?target=text":
            self._send(200, CATALOGUE_TEXT, "text/plain; charset=utf-8")
        else:
            self._send(404, {"ok": False, "error": "not_found"})

    def do_POST(self):
        if not self._authorised():
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/v1/call/clock.lisboa.now" and isinstance(body.get("input"), dict):
            self._send(200, {"ok": True, "output": {"time": "2026-12-03T10:00:00+00:00"}})
        else:
            self._send(404, {"ok": False, "error": "unknown_method", "requested": self.path.rsplit("/", 1)[-1]})


def start():
    """Start on a free port in a background thread. Returns the server."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
