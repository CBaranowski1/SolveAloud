"""Exercise the real loopback transport with a simulated wearable and tutor."""
import base64
import http.client
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import glasses_port as bridge
from examples import glasses_client as client
from test_send_photo import JPEG


class GlassesPort(TestCase):
    def setUp(self):
        self.port = bridge.Port(port=0)
        self.addCleanup(self.port.disable)
        self.assertFalse(self.port.status()["enabled"])
        self.session = self.port.enable()
        self.token = self.session["token"]
        self.address = ("127.0.0.1", self.session["port"])
        self.adapter = client.Adapter(self.token, self.session["port"])

    def post(self, data, path="/v1/capture", extra=(), *, token=None, size=None):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        headers = [f"POST {path} HTTP/1.1", "Host: %s:%s" % self.address,
                   "Authorization: Bearer " + (self.token if token is None else token),
                   "Content-Type: application/json", *extra,
                   f"Content-Length: {len(body) if size is None else size}", "", ""]
        with socket.create_connection(self.address, timeout=3) as sock:
            sock.sendall("\r\n".join(headers).encode() + body)
            sock.shutdown(socket.SHUT_WR)
            with http.client.HTTPResponse(sock) as response:
                response.begin()
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
                self.assertEqual(response.getheader("Connection"), "close")
                self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
                raw = response.read()
                self.assertNotIn(self.token.encode(), raw)
                return response.status, json.loads(raw)

    def test_camera_review_tutor_and_single_delivery(self):
        sdk, tutor = Mock(), Mock(return_value="The derivative of x² is 2x.")
        sdk.take_photo.return_value = JPEG
        receipt = self.adapter.capture(title="  Calculus  ", jpeg=sdk.take_photo())
        self.assertEqual(self.port.status(), {"enabled": True, "pending": True, "port": self.address[1]})
        self.assertFalse(self.port.reply(receipt, "Unreviewed"))
        self.assertIsNone(self.adapter.answer(receipt))
        self.assertEqual(self.post({"text": "other"})[0], 409)
        tutor.assert_not_called()
        item = self.port.take()
        self.assertEqual(item["id"], receipt)
        self.assertEqual(item["title"], "Calculus")
        self.assertEqual(item["text"], "")
        self.assertTrue(item["image"].startswith(bridge.JPEG_URL))
        clean = base64.b64decode(item["image"].split(",")[1])
        self.assertIn(b"PrivateExample", JPEG)
        self.assertNotIn(b"PrivateExample", clean)
        self.assertIsNone(self.port.take())
        self.assertFalse(self.port.status()["pending"])
        self.assertIsNone(self.adapter.answer(receipt))
        self.assertFalse(self.port.reply("wrong", "Private"))
        self.assertFalse(self.port.reply(receipt, "  "))
        answer = tutor("d/dx x²")
        self.assertTrue(self.port.reply(receipt, answer))
        self.assertFalse(self.port.reply(receipt, "Replacement"))
        self.assertEqual(self.post({"id": "z" * 32}, "/v1/answer")[0], 404)
        sdk.speak(self.adapter.wait(receipt))
        sdk.speak.assert_called_once_with(answer)
        self.assertEqual(self.post({"id": receipt}, "/v1/answer")[0], 404)
        self.assertFalse(self.port.reply(receipt, answer))

    def test_transcript_and_replaced_capture(self):
        first = self.adapter.capture(text="  What is Δt? \r\n")
        self.assertEqual(self.port.take()["text"], "What is Δt?")
        self.assertTrue(self.port.reply(first, "Private answer"))
        second = self.adapter.capture(text="What is Δx?")
        self.assertNotEqual(first, second)
        self.assertIsNone(self.adapter.answer(second))
        self.assertEqual(self.port.take()["id"], second)
        self.assertFalse(self.port.reply(first, "Stale"))
        self.assertEqual(self.post({"id": first}, "/v1/answer")[0], 404)
        self.assertIsNone(self.adapter.answer(second))

    def test_disable_invalidates_uploads_and_rotates_key(self):
        self.assertEqual(self.session, self.port.enable())
        old = self.port._server
        self.assertEqual(old.server_address, self.address)
        receipt = self.adapter.capture(text="First")
        self.port.take()
        self.assertTrue(self.port.reply(receipt, "Private"))
        self.adapter.capture(text="Second")
        self.port.disable()
        self.port.disable()
        self.assertFalse(self.port.status()["enabled"])
        self.assertIsNone(self.port.take())
        session = self.port.enable()
        self.address = ("127.0.0.1", session["port"])
        self.assertNotEqual(self.token, session["token"])
        self.assertEqual(self.post({"text": "Invalid key"})[0], 401)
        self.assertEqual(self.post({"id": receipt}, "/v1/answer", token=session["token"])[0], 404)
        self.assertEqual(self.port._submit(old, {"id": receipt})[0], 401)
        self.assertFalse(self.port.status()["pending"])

    def test_expiry(self):
        receipt = self.adapter.capture(text="Draft")
        with patch.object(bridge.time, "monotonic", return_value=time.monotonic() + 301):
            self.assertIsNone(self.port.take())
            self.assertEqual(self.post({"id": receipt}, "/v1/answer")[0], 404)
        receipt = self.adapter.capture(text="Another draft")
        self.port.take()
        self.port.reply(receipt, "Private")
        with patch.object(bridge.time, "monotonic", return_value=time.monotonic() + 1801):
            self.assertEqual(self.post({"id": receipt}, "/v1/answer")[0], 404)

    def test_only_loopback_authenticated_native_clients(self):
        self.assertEqual(self.post({"text": "x"}, token="")[0], 401)
        for status, header in (
                (401, "Authorization: Bearer " + self.token),
                (403, "Origin: null"), (403, "Sec-Fetch-Site: same-site"), (403, "Host: other"),
                (400, "Transfer-Encoding: chunked"), (400, "Content-Length: 1"),
                (415, "Content-Type: application/json"), (415, "Content-Encoding: gzip")):
            with self.subTest(status=status):
                self.assertEqual(self.post({"text": "x"}, extra=[header])[0], status)
        for path in ("/v1/reading", "/v1/chat/completions", "/v1/capture?key=oops"):
            self.assertEqual(self.post({"text": "x"}, path)[0], 404)
        self.assertEqual(self.post({}, size=9_000_000)[0], 413)
        self.assertEqual(self.post({}, size=100)[0], 400)
        self.assertFalse(self.port.status()["pending"])

    def test_strict_content(self):
        for data in (
                [], {}, {"text": "  "}, {"text": "x" * 50_001}, {"text": 1},
                {"image": bridge.JPEG_URL + "/9j/2Q=="}, {"image": "file:///private.jpg"},
                {"image": bridge.JPEG_URL + "%%%"}, {"title": "a\nb", "text": "x"},
                {"text": "hi", "save": True}, {"text": "hi", "image": "x"},
                {"text": "\x1b[32m"}, b'{"text":"x","text":"y"}', b'{"text":"\xff"}',
                b'{"text":"\\ud800"}'):
            self.assertEqual(self.post(data)[0], 400)
        self.assertEqual(self.post({"id": []}, "/v1/answer")[0], 400)
        self.assertFalse(self.port.status()["pending"])
        self.assertEqual(self.post({"text": "Valid"})[0], 201)

    def test_cli_readback(self):
        def share(receipt):
            self.assertEqual(self.port.take()["id"], receipt)
            self.assertTrue(self.port.reply(receipt, "Vector field"))
            return self.adapter.answer(receipt)
        with tempfile.TemporaryDirectory() as folder, patch.object(client.getpass, "getpass",
                return_value=self.token), patch.object(client, "Adapter", return_value=self.adapter), \
                patch.object(self.adapter, "wait", side_effect=share), patch.object(client, "speak") as speak, \
                patch("builtins.print") as printed:
            path = Path(folder) / "text.txt"
            path.write_text("Δt", encoding="utf-8")
            client.main(["--text-file", str(path), "--speak"])
            speak.assert_called_once_with("Vector field")
            self.assertNotIn(self.token, str(printed.call_args_list))

    def test_local_speech_treats_answer_as_data(self):
        text = 'Δt " ; $var & echo'
        for platform in ("win32", "darwin", "linux"):
            with self.subTest(platform=platform), patch.object(sys, "platform", platform), \
                    patch.object(Path, "is_file", return_value=True), \
                    patch.dict(os.environ, {"SystemRoot": "C:/Windows"}), \
                    patch.object(client.subprocess, "run") as run:
                client.speak(text)
                self.assertNotIn(text, str(run.call_args.args))
                self.assertFalse(run.call_args.kwargs.get("shell"))
                self.assertEqual(run.call_args.kwargs["input"], text.encode())
