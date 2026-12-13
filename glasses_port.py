"""Opt-in loopback bridge for one still or transcript, reviewed on the desktop.

No vault, model or filesystem access. The dashboard owns the Port and decides
whether to share a reply. See docs/GLASSES-PORT.md for the adapter protocol.
"""
import base64
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import secrets
import socket
import threading
import time

import photo_clean


HOST, PORT = "127.0.0.1", 18933
MAX_JPEG = 1_500_000
MAX_TEXT = 50_000
JPEG_URL = "data:image/jpeg;base64,"
PENDING_SECONDS = 300
ANSWER_SECONDS = 1800


def _text(value, limit, *, single_line=False):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError
    value = value.strip()
    if not value or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]", value):
        raise ValueError
    if single_line and len(value.splitlines()) != 1:
        raise ValueError
    return value


def _capture(payload):
    if set(payload) - {"title", "text", "image"} or ("text" in payload) == ("image" in payload):
        raise ValueError
    item = {"id": secrets.token_urlsafe(24), "text": "", "image": "",
            "title": _text(payload.get("title", "Glasses capture"), 120, single_line=True)}
    if "text" in payload:
        item["text"] = _text(payload["text"], MAX_TEXT)
    else:
        image = payload["image"]
        if not isinstance(image, str) or not image.startswith(JPEG_URL):
            raise ValueError
        raw = base64.b64decode(image[len(JPEG_URL):], validate=True)
        if len(raw) > MAX_JPEG:
            raise ValueError
        item["image"] = JPEG_URL + base64.b64encode(photo_clean.jpeg(raw)).decode("ascii")
    return item


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


class _Handler(BaseHTTPRequestHandler):
    server_version = "SolveAloud"
    sys_version = ""

    def log_message(self, *args):
        pass  # No request logs. A misconfigured adapter could put secrets in its URL.

    def send_error(self, code, message=None, explain=None):
        self.close_connection = True
        self._respond(code, {"error": "Unsupported request."})

    def _respond(self, status, result):
        body = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.close_connection = True
        h = self.headers
        if (h.defects or "Origin" in h or "Sec-Fetch-Site" in h
                or h.get_all("Host") != [f"{HOST}:{self.server.server_port}"]):
            return self._respond(403, {"error": "Local adapters only."})
        auth = h.get_all("Authorization", [])
        if len(auth) != 1 or not hmac.compare_digest(auth[0].encode(), self.server.access):
            return self._respond(401, {"error": "Pairing required."})
        if self.path not in ("/v1/capture", "/v1/answer"):
            return self._respond(404, {"error": "Unknown request."})
        lengths = h.get_all("Content-Length", [])
        if ("Transfer-Encoding" in h or "Expect" in h or len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,10}", lengths[0])):
            return self._respond(400, {"error": "One content length required."})
        if ("Content-Encoding" in h or len(h.get_all("Content-Type", [])) != 1
                or h.get_content_type() != "application/json"):
            return self._respond(415, {"error": "Send uncompressed JSON."})
        size = int(lengths[0])
        uploading = self.path == "/v1/capture"
        if not 0 < size <= (4 * ((MAX_JPEG + 2) // 3) + 2048 if uploading else 256):
            return self._respond(413, {"error": "Invalid body size."})
        try:
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
            if not isinstance(data, dict):
                raise ValueError
            if uploading:
                item = _capture(data)
                result = self.server.owner._submit(self.server, item)
            else:
                if set(data) != {"id"} or not re.fullmatch(r"[a-zA-Z0-9_-]{32}", data["id"]):
                    raise ValueError
                result = self.server.owner._answer(self.server, data["id"])
        except (ValueError, TypeError, RecursionError):
            return self._respond(400, {"error": "Invalid capture or receipt."})
        self._respond(*result)


class _Server(ThreadingHTTPServer):
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")
    allow_reuse_port = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        self.slots = threading.BoundedSemaphore(4)
        super().server_bind()

    def process_request(self, request, address):
        request.settimeout(5)
        if not self.slots.acquire(False):
            return self.shutdown_request(request)
        super().process_request(request, address)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def service_actions(self):
        with self.owner._lock:
            self.owner._expire()


class Port:
    """One dashboard session. Constructing a Port does not open a socket."""

    def __init__(self, port=PORT):
        self._port = port
        self._lock = threading.Lock()
        self._lifecycle = threading.Lock()
        self._server = self._pending = self._reviewed = self._reply = None
        self._pending_until = self._reply_until = 0

    def enable(self):
        with self._lifecycle, self._lock:
            if self._server is None:
                server = _Server((HOST, self._port), _Handler)
                server.owner = self
                server.access = ("Bearer " + secrets.token_urlsafe(24)).encode()
                try:
                    threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True).start()
                except RuntimeError:
                    server.server_close()
                    raise
                self._server = server
            return {"enabled": True, "port": self._server.server_port,
                    "token": self._server.access.decode()[7:]}

    def disable(self):
        with self._lifecycle:
            with self._lock:
                server = self._server
                self._server = self._pending = self._reviewed = self._reply = None
            if server is not None:
                server.shutdown()
                server.server_close()

    def _expire(self):
        now = time.monotonic()
        if now >= self._pending_until:
            self._pending = None
        if now >= self._reply_until:
            self._reviewed = self._reply = None

    def status(self):
        with self._lock:
            self._expire()
            return {"enabled": self._server is not None, "pending": self._pending is not None,
                    "port": self._server.server_port if self._server else self._port}

    def _submit(self, server, item):
        with self._lock:
            # Recheck identity after parsing. Revocation must invalidate in-flight uploads.
            if self._server is not server:
                return 401, {"error": "Session closed."}
            self._expire()
            if self._pending is not None:
                return 409, {"error": "Review the pending capture first."}
            self._pending = item
            self._pending_until = time.monotonic() + PENDING_SECONDS
            return 201, {"id": item["id"]}

    def take(self):
        with self._lock:
            self._expire()
            item, self._pending = self._pending, None
            if item:
                self._reviewed, self._reply = item["id"], None
                self._reply_until = time.monotonic() + ANSWER_SECONDS
            return item

    def reply(self, receipt, text):
        """Share one answer only for the latest capture taken by this dashboard."""
        with self._lock:
            self._expire()
            if not self._reviewed or self._reviewed != receipt or self._reply is not None:
                return False
            try:
                self._reply = _text(text, 100_000)
            except ValueError:
                return False
            return True

    def _answer(self, server, receipt):
        with self._lock:
            self._expire()
            if self._server is not server:
                return 401, {"error": "Session closed."}
            if self._pending and hmac.compare_digest(self._pending["id"], receipt):
                return 200, {"status": "waiting"}
            if not self._reviewed or not hmac.compare_digest(self._reviewed, receipt):
                return 404, {"error": "Unknown or expired receipt."}
            if self._reply is None:
                return 200, {"status": "waiting"}
            text, self._reviewed, self._reply = self._reply, None, None
            return 200, {"status": "ready", "text": text}
