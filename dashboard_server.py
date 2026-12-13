"""Open the private desktop vault on this computer. No headset or model required."""
import argparse
import contextlib
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import threading
import webbrowser
from zipfile import ZipFile

import answer_review
import dashboard_benchmarks
import dashboard_store as store
import glasses_port
import harness

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
MAX_REQUEST = 16 * 1024 * 1024
TYPES = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript",
    ".css": "text/css", ".woff2": "font/woff2", ".woff": "font/woff", ".svg": "image/svg+xml",
    ".ttf": "font/ttf", ".wasm": "application/wasm", ".gz": "application/gzip",
}
CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
       "connect-src 'self' blob: data:; img-src 'self' blob: data:; media-src 'self' blob: data:; "
       "worker-src 'self' blob:; object-src 'none'; frame-src 'none'; frame-ancestors 'none'; "
       "base-uri 'none'; form-action 'none'")


def assets():
    """Serve known app resources, never a directory or a caller-supplied file path."""
    data = (ROOT / "SolveAloud-Quest.apk").read_bytes()
    digest = (ROOT / "SHA256SUMS.txt").read_text("ascii").split()[0]
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Restore SolveAloud-Quest.apk for the offline reading tools.")
    files = {}
    with ZipFile(io.BytesIO(data)) as apk:
        for name in apk.namelist():
            if name.startswith("assets/vendor/") or name in {
                    "assets/ingest.js", "assets/scan.js", "assets/engine.js", "assets/fallback.js"}:
                if not name.endswith("/"):
                    files[name[6:]] = apk.read(name)
    for name in ("index.html", "app.js", "style.css", "charts.js", "voice.js", "capture.js",
                 "capture.css", "icons.svg", "geist.woff2", "solvealoud.svg"):
        files["/" + name] = (ROOT / "dashboard" / name).read_bytes()
    files["/"] = files["/index.html"]
    return files


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def ask(bridge, key, data):
    """Use the same retrieval, topic routing, budgets and checks as a paired Quest."""
    if not bridge:
        raise Problem(409, "Start Desktop with Qwen to use the tutor.")
    task, question, page = data.get("task"), data.get("question"), data.get("page", 1)
    reading = data.get("id")
    prior = data.get("prior", "")
    if not (harness.valid_id(reading) and isinstance(task, str) and task in harness.GUIDANCE
            and type(page) is int and 1 <= page <= 4000 and isinstance(question, str)
            and 0 < len(question.strip()) <= 12000 and isinstance(prior, str) and len(prior) <= 9000):
        raise ValueError()
    content = "[[SOLVEALOUD_REQUEST]]\n" + (prior + "\n" if prior else "") + "Student request: " + question
    body = json.dumps({"solvealoud": {"task": task, "id": reading, "page": page, "revision": data.get("revision")},
                       "messages": [{"role": "user", "content": content}]}).encode()
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    try:
        with contextlib.closing(http.client.HTTPConnection(HOST, bridge, timeout=360)) as conn:
            conn.request("POST", harness.ROUTE, body, headers)
            res = conn.getresponse()
            if res.status == 400:
                raise Problem(409, "The reading may have changed. Reopen the current copy before asking.")
            if res.status == 429:
                raise Problem(429, "The tutor is busy with another question. Try again in a moment.")
            if res.status != 200:
                raise Problem(502, "The tutor could not answer. Check the model window or try a shorter request.")
            plan = res.readline(65536)
            if not plan.startswith(b"data: ") or not isinstance(json.loads(plan[6:]).get("solvealoud_plan"), dict):
                raise ValueError()
            answer, partial = answer_review.collect(res, lambda: None)
            return {"text": answer, "partial": partial}
    except (http.client.HTTPException, OSError, ValueError) as error:
        raise Problem(502, "The answer was interrupted. Check the tutor window and try again.") from error


def change_stamp():
    """A hint to refresh, never a substitute for the reading revision check."""
    try:
        return str(harness.db_path().stat().st_mtime_ns)
    except FileNotFoundError:
        return ""


class Handler(BaseHTTPRequestHandler):
    server_version = "SolveAloud"
    sys_version = ""
    timeout = 12

    def log_message(self, *args):
        pass  # URLs and reading identifiers are private.

    def send_data(self, data, mime="application/json", status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(self), microphone=(self), geolocation=()")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def route(self):
        server = self.server
        post = self.command == "POST"
        if (any(len(self.headers.get_all(h, [])) > 1 for h in
                ("Authorization", "Sec-Fetch-Site", "Content-Type")) or
                self.headers.get_all("Host") != [server.address] or
                self.headers.get_all("Origin", [] if post else [server.origin]) != [server.origin] or
                self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin")):
            raise Problem(403, "Open the local link from SolveAloud.")
        if not post and self.path in server.files:
            mime = TYPES.get(Path(self.path).suffix, "text/html; charset=utf-8" if self.path == "/"
                             else "application/octet-stream")
            return self.send_data(server.files[self.path], mime)
        if not self.path.startswith("/api/"):
            raise KeyError()
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), server.auth):
            raise Problem(401, "Reopen the private dashboard link from the launcher.")
        path = self.path[5:]
        if not post:
            if path == "overview":
                stamp = change_stamp()
                return self.send_data(dict(store.overview(), tutor=bool(server.bridge),
                                           stamp=stamp, glasses=server.port.status()))
            if path == "updates":
                return self.send_data({"stamp": change_stamp(), "glasses": server.port.status()})
            if path == "benchmarks":
                return self.send_data(dashboard_benchmarks.snapshot())
            if path == "devices":
                return self.send_data(server.port.status())
            match = re.fullmatch(r"book/([a-zA-Z0-9_-]{1,100})", path)
            if match:
                return self.send_data(store.book(match[1]))
            match = re.fullmatch(r"image/([a-zA-Z0-9_-]{1,100})/([0-9]{1,4})", path)
            if match:
                return self.send_data(store.image(match[1], int(match[2])), "image/jpeg")
            raise KeyError()
        if self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers:
            raise Problem(415, "Send JSON.")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch("[0-9]{1,9}", lengths[0]):
            raise Problem(411, "Missing length.")
        size = int(lengths[0])
        if not 0 < size <= (MAX_REQUEST if path == "create" else 512 * 1024):
            raise Problem(413, "Reduce the size of the reading or attachments.")
        raw = self.rfile.read(size)
        if len(raw) != size:
            raise ValueError()
        data = json.loads(raw.decode())
        if not isinstance(data, dict):
            raise ValueError()
        actions = {
            "create": store.create, "edit": store.edit, "delete": lambda d: store.delete(d["id"]),
            "rate": store.rate, "quiz": store.quiz, "extract": store.extract,
            "chat": lambda d: ask(server.bridge, server.key, d),
            "enable": lambda _: server.port.enable(), "disable": lambda _: server.port.disable() or {"ok": True},
            "take": lambda _: server.port.take(), "reply": lambda d: {"ok": server.port.reply(d["id"], d["text"])},
        }
        self.send_data(actions[path](data))

    def dispatch(self):
        try:
            self.route()
        except Problem as exc:
            self.send_data({"error": str(exc)}, status=exc.status)
        except KeyError:
            self.send_data({"error": "Item unavailable. Refresh the vault."}, status=404)
        except (ValueError, TypeError, RecursionError, OverflowError):
            self.send_data({"error": "Check the reading, attachments and field lengths."}, status=400)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except (OSError, sqlite3.Error, RuntimeError):
            self.send_data({"error": "Check local storage permissions or whether the device port is busy."}, status=503)

    do_GET = do_POST = dispatch


class Dashboard(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        self.slots = threading.BoundedSemaphore(20)
        super().server_bind()

    def process_request(self, request, client_address):
        if not self.slots.acquire(False):
            return self.shutdown_request(request)
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def __init__(self, port=0, *, bridge=None, key=None):
        self.files = assets()
        self.bridge, self.key = bridge, key
        self.port = glasses_port.Port()
        super().__init__((HOST, port), Handler)
        self.address = "{}:{}".format(*self.server_address)
        self.origin = "http://" + self.address
        secret = secrets.token_hex(32)
        self.auth = ("Bearer " + secret).encode()
        self.url = self.origin + "/#" + secret

    def start(self, open_browser=True):
        threading.Thread(target=self.serve_forever, daemon=True).start()
        print("Dashboard running on this computer. Keep this window open.", flush=True)
        if not open_browser or not webbrowser.open(self.url):
            print("Private link for this session. Do not share it.\n" + self.url, flush=True)
        return self

    def shutdown(self):
        super().shutdown()
        self.server_close()
        self.port.disable()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true", help="Print the private link without opening a browser")
    parser.add_argument("--port", type=int, default=0, help="Local port (random by default)")
    opt = parser.parse_args()
    server = Dashboard(opt.port).start(not opt.no_open)
    try:
        print("Press Ctrl+C to stop.", flush=True)
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
