"""Desktop launcher checks using in-memory model bytes and a simulated loopback server."""
import contextlib
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import start_tutor as t


DATA = b"GGUF-for-unit-tests"
KEY = "123456789012"


class Response(io.BytesIO):
    def __init__(self, offset=0):
        super().__init__(DATA[offset:])
        self.status = 206 if offset else 200
        self.headers = {"Content-Length": str(len(DATA) - offset)}
        if offset:
            self.headers["Content-Range"] = "bytes {}-{}/{}".format(offset, len(DATA)-1, len(DATA))

    def geturl(self):
        return "https://example.invalid/download"


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / t.FILE
        self.part = Path(str(self.path) + ".part")
        self.patch(patch.multiple(t, SIZE=len(DATA), DIGEST=hashlib.sha256(DATA).hexdigest()))
        self.patch(patch("sys.stdout", new=io.StringIO()))
        self.fetch = self.patch(patch("urllib.request.urlopen"))
        self.confirm = self.patch(patch("builtins.input", return_value="y"))
        self.patch(patch("shutil.disk_usage", return_value=Mock(free=100 * 2**30)))

    def patch(self, obj):
        self.addCleanup(obj.stop)
        return obj.start()

    def test_no_download_without_opt_in(self):
        self.confirm.return_value = "no"
        with self.assertRaises(t.Problem):
            t.get_model(self.path)
        self.fetch.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_zero_length_partial_and_existing(self):
        self.part.touch()
        self.fetch.return_value = Response()
        t.get_model(self.path)
        self.assertEqual(self.path.read_bytes(), DATA)
        self.assertFalse(self.part.exists())
        t.get_model(self.path)
        self.fetch.assert_called_once()
        self.confirm.assert_called_once()

    def test_resume(self):
        self.part.write_bytes(DATA[:6])
        self.fetch.return_value = Response(6)
        t.get_model(self.path)
        self.assertEqual(self.fetch.call_args.args[0].get_header("Range"), "bytes=6-")
        self.assertEqual(self.path.read_bytes(), DATA)

    def test_ignored_range(self):
        self.part.write_bytes(DATA[:6])
        self.fetch.return_value = Response()
        with self.assertRaises(t.Problem):
            t.get_model(self.path)
        self.assertEqual(self.part.read_bytes(), DATA[:6])
        self.assertFalse(self.path.exists())

    def test_hash_mismatch(self):
        self.part.write_bytes(DATA[:-1] + b"Q")
        with self.assertRaisesRegex(t.Problem, "Checksum mismatch"):
            t.get_model(self.path)
        self.fetch.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_wrong_usb_target(self):
        for responses in (["unknown"], ["5555:6789"], ["ABC123","unauthorized"],
                          ["ABC123","device","Quest 3S","other"]):
            with patch.object(t, "command", side_effect=responses), self.assertRaises(t.Problem):
                t.quest("adb")

    def test_adb_daemon_messages(self):
        result = Mock(returncode=0, stdout="ABC123\n",stderr="* daemon started *\n")
        with patch("subprocess.run", return_value=result):
            self.assertEqual(t.command(["adb","-d","get-serialno"]), "ABC123")

    def test_usb_target_selection(self):
        with patch.object(t, "command", side_effect=["ABC123","device","Quest 3"]) as run:
            self.assertEqual(t.quest("adb"), ["adb","-s","ABC123"])
            self.assertEqual(run.call_args_list[0].args[0], ["adb","-d","get-serialno"])

    def test_desktop_amd(self):
        hw={"cards":{"AMD Radeon RX 7900 XTX":24*2**30},"gpu":[],"threads":12,"logical":32,
            "system":"Windows","arch":"x64","cpu":"Simulated 16-core CPU","ram":64*2**30,"free":40*2**30}
        listing="  Vulkan0: AMD Radeon(TM) Graphics (32768 MiB, 30203 MiB free)\n  Vulkan1: AMD Radeon RX 7900 XTX (24576 MiB, 22000 MiB free)"
        self.assertEqual(t.hardware.choose(hw,listing),"vulkan")
        self.assertEqual(hw["device"],"Vulkan1")
        self.assertIn("Likely to fit"," ".join(t.hardware.report(hw,"vulkan")))
        args=t.server_command("server",self.path,"--device --fit-target --reasoning [on|off] --reasoning-budget N",hw,"proof.gguf",True)
        for flag,value in [("--device","Vulkan1"),("--threads","12"),("--threads-batch","16"),("--fit-target","2048"),
                           ("--lora","proof.gguf"),("--reasoning","on"),("--reasoning-budget","768")]:
            self.assertEqual(args[args.index(flag)+1],value)
        self.assertEqual(t.hardware.choose(hw,listing,"cpu"),"cpu")
        self.assertEqual(t.hardware.choose(hw,listing.splitlines()[0]),"cpu")
        args=t.server_command("server",self.path,"--device --reasoning [on|off]",hw)
        self.assertEqual(args[args.index("--n-gpu-layers")+1],"0")
        self.assertEqual(args[args.index("--reasoning")+1],"off")

    def test_metal_memory_shared(self):
        hw={"cards":{},"gpu":[]}
        self.assertEqual(t.hardware.choose(hw,"  Metal0: Apple M4 Max (65000 MiB, 40960 MiB free)"),"metal")
        self.assertEqual(hw["vram"],0)
        with self.assertRaises(ValueError):
            t.hardware.choose(hw,"","cuda")

    def test_private_report(self):
        hw={"cards":{},"gpu":[],"threads":12,"logical":32,"system":"Windows","arch":"x64",
            "cpu":"Simulated 16-core CPU","ram":64*2**30,"free":40*2**30}
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(t.hardware,"detect",return_value=hw))
            stack.enter_context(patch.object(t,"executable",return_value="/Users/Private/bin/app"))
            stack.enter_context(patch.object(t,"inspect_server",return_value=""))
            stack.enter_context(patch.object(t,"quest",return_value=["adb","-s","SECRETSERIAL"]))
            stack.enter_context(patch.object(Path,"home",return_value=self.path.parent))
            stack.enter_context(patch.object(sys,"argv",["launcher","--diagnose"]))
            t.main()
            report=(self.path.parent / "SolveAloud/SolveAloud-hardware.txt").read_text()
            self.assertNotIn("SECRETSERIAL",report)
            self.assertNotIn("Private",report)
            self.assertIn("one authorized Quest 3",report)
            self.fetch.assert_not_called()
            self.confirm.assert_not_called()

    def test_chat_template_switches_off_unrequested_thinking(self):
        args = t.server_command('server',self.path,'--jinja --chat-template-file --reasoning [on|off|auto]',adaptive=True)
        self.assertEqual(args[args.index('--chat-template-file')+1],str(t.CHAT_TEMPLATE))
        self.assertIn('--jinja',args)
        self.assertIn('enable_thinking', t.CHAT_TEMPLATE.read_text())
        self.assertEqual(args[args.index('--reasoning')+1],'auto')

    def test_server_command(self):
        args = t.server_command("server", self.path, "--no-webui --reasoning [on|off]")
        for flag, expected in (("--model", str(self.path)), ("--host","127.0.0.1"), ("--port","18932"),
                               ("--alias", t.MODEL), ("--ctx-size","16384"), ("--parallel","1"),
                               ("--n-gpu-layers","auto"), ("--reasoning","off")):
            self.assertEqual(args[args.index(flag)+1], expected)
        self.assertIn("--no-webui",args)
        self.assertNotIn("--api-key",args)
        self.assertNotIn(KEY,args)

    def test_require_engine_environment_support(self):
        flags = "--api-key --alias --n-gpu-layers --parallel"
        for suffix in ["", " (env: LLAMA_API_KEY_FILE)"]:
            with patch.object(t, "command", side_effect=["server", flags + suffix]):
                with self.assertRaisesRegex(t.Problem, "LLAMA_API_KEY"):
                    t.inspect_server("server", {})
        help_text = flags + " (env: LLAMA_API_KEY)"
        with patch.object(t, "command", side_effect=["server", help_text]):
            self.assertEqual(t.inspect_server("server", {}), help_text)

    def test_engine_key_is_fresh_and_child_only(self):
        env = {"PATH":"example", "llama_api_key":"old", "LLAMA_ARG_API_KEY_FILE":"old-file"}
        before = env.copy()
        with patch("subprocess.Popen") as start:
            keys = [t.start_engine(["server"], env)[1] for _ in range(2)]
        self.assertNotEqual(keys[0], keys[1])
        self.assertEqual(env, before)
        for key, call in zip(keys, start.call_args_list):
            self.assertRegex(key, r"^[0-9a-f]{48}$")
            self.assertEqual(call.args[0], ["server"])
            self.assertEqual(call.kwargs["env"], {"PATH":"example", "LLAMA_API_KEY":key})
            self.assertNotEqual(t.os.environ.get("LLAMA_API_KEY"), key)

    def test_local_chat_probe(self):
        seen = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def answer(self, status, body):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                seen.append(self.path)
                self.answer(200, {"status":"ok"})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((self.path, body["model"], body["max_tokens"]))
                if self.headers.get("Authorization") == "Bearer " + KEY:
                    self.answer(200, {"choices":[{"message":{"content":"OK"}}]})
                else:
                    self.answer(401, {"error":"auth required"})
        with HTTPServer((t.HOST, 0),Handler) as http:
            worker = threading.Thread(target=http.serve_forever, daemon=True)
            worker.start()
            try:
                with patch.object(t, "PORT", http.server_port):
                    t.ready(Mock(**{"poll.return_value":None}), KEY)
            finally:
                http.shutdown()
                worker.join()
        self.assertEqual(seen, ["/health"] + [("/v1/chat/completions", t.MODEL, 1)]*2)

    def test_no_bridge_to_unauthenticated_server(self):
        with patch.object(t, "request", return_value=(200, b"{}")), self.assertRaises(t.Problem):
            t.ready(Mock(**{"poll.return_value":None}),KEY)

    def test_tunnel_lifetime(self):
        target = ["adb","-s","ABC123"]
        with contextlib.ExitStack() as stack:
            harness = Mock()
            stack.enter_context(patch.dict("sys.modules", {"harness":harness}))
            ready = stack.enter_context(patch.object(t, "ready"))
            stack.enter_context(patch.object(t, "quest", return_value=target))
            stack.enter_context(patch.object(t.sys.stdin,"isatty",return_value=False))
            start = stack.enter_context(patch("subprocess.Popen"))
            proc = start.return_value
            proc.poll.return_value = None
            bridge = stack.enter_context(patch.object(t,"command"))
            stack.enter_context(patch("threading.Event.wait",side_effect=KeyboardInterrupt))
            with self.assertRaises(KeyboardInterrupt):
                t.run_session("adb",target,["server"],{},KEY)
            self.assertEqual([call.args[0] for call in bridge.call_args_list],[
                target + ["reverse","--no-rebind","tcp:18931","tcp:18931"],
                target + ["reverse","--remove","tcp:18931"]])
            engine_key = start.call_args.kwargs["env"]["LLAMA_API_KEY"]
            self.assertNotEqual(engine_key, KEY)
            self.assertNotIn(KEY, start.call_args.args[0])
            self.assertNotIn(KEY, start.call_args.kwargs["env"].values())
            self.assertIn(KEY, sys.stdout.getvalue())
            self.assertNotIn(engine_key, sys.stdout.getvalue())
            ready.assert_called_once_with(proc, engine_key)
            harness.start_bridge.assert_called_once_with(KEY, engine_key=engine_key)
            harness.start_bridge.return_value.shutdown.assert_called_once()
            proc.terminate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
