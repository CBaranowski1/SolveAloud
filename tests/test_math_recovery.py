"""Local wire checks for strict completion, recovery, resume and interruption."""
from contextlib import ExitStack, redirect_stdout
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from stem import math_check as screen
import dashboard_benchmarks
from test_answer_review import Engine, wire


class Checkpoint(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.output = self.stack.enter_context(redirect_stdout(io.StringIO()))
        self.folder = Path(self.stack.enter_context(TemporaryDirectory()))
        self.file = self.folder / "report.json"
        self.server = self.stack.enter_context(ThreadingHTTPServer((screen.tutor.HOST, 0), Engine))
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.stack.callback(self.server.shutdown)
        self.server.calls, self.server.replies = [], []
        self.key = secrets.token_hex(24)
        self.server.expected = "Bearer " + self.key
        self.proc = MagicMock()
        self.proc.poll.return_value = None
        self.proc.terminate.side_effect = self.stop
        self.version = "version: test"
        self.stack.enter_context(patch.multiple(
            screen.tutor.hardware, detect=lambda: {"threads":2, "logical":4},
            choose=lambda hw, devices, backend: backend))
        self.stack.enter_context(patch.multiple(
            screen.tutor, PORT=0, executable=lambda *_: str(self.folder / "llama-server"),
            inspect_server=lambda *_: "--chat-template-file --jinja",
            command=lambda *_: self.version, get_model=lambda *_: None,
            ready=lambda *_: None, start_engine=self.start))

    def start(self, args, env, **kwargs):
        screen.tutor.PORT = self.server.server_port
        return self.proc, self.key

    def stop(self):
        screen.tutor.PORT = 0

    def check(self, *replies, **changes):
        self.server.calls = []
        self.server.replies = list(replies)
        args = dict(items=[1], tokens=192, parallel=1, direct=False, model=str(self.folder / "model"),
                    server=None, output=str(self.file), backend="cpu", resume=False)
        return screen.run(SimpleNamespace(**dict(args, **changes)))

    def read(self):
        report = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertIsNone(screen.validate_report(report))
        for content in (self.output.getvalue(), json.dumps(report)):
            self.assertNotIn(self.key, content)
            self.assertNotIn("hidden", content)
        return report

    def test_incomplete_retry_after_all_new_ids_and_never_rescore_wrong(self):
        self.assertEqual(self.check(wire("FINAL: 5", finish="length"), wire("FINAL: 0"),
                                    wire("FINAL: 40"), wire("Method\nFINAL: 5"), items=[1,2,3]), 0)
        report = self.read()
        self.assertTrue(report["complete"])
        self.assertEqual((report["attempted"],report["answered"],report["first_pass_correct"]), (3,3,1))
        self.assertEqual([r["correct"] for r in report["results"]], [True,False,True])
        self.assertEqual([r["got"] for r in report["results"]], [5,0,40])
        self.assertEqual([a["status"] for a in report["results"][0]["attempts"]], ["cutoff","returned"])
        self.assertEqual([a["max_tokens"] for a in self.server.calls], [192,192,192,768])
        for i, data in zip([1,2,3,1], self.server.calls):
            row = screen.questions()[i-1]
            self.assertEqual(data["messages"][1]["content"], row["question"])
            self.assertNotIn(row["solution"], str(data))
        self.assertNotIn("Method", self.output.getvalue())

    def test_complete_all_32_in_parallel_even_after_a_failed_initial_request(self):
        # Use a fixed wrong response independent of the answer key. Each input
        # should be generated exactly once except the incomplete first stream.
        results = [wire("unscored")] + [wire("FINAL: -123456")] * 32
        self.assertEqual(self.check(*results, items=None, parallel=4), 0)
        report = self.read()
        self.assertEqual((report["attempted"], report["answered"], report["unresolved"]), (32, 32, []))
        self.assertEqual(len(self.server.calls), 33)
        self.assertEqual(sum(len(r["attempts"]) > 1 for r in report["results"]), 1)
        self.assertEqual([r["id"] for r in report["results"]], list(range(1,33)))
        self.assertEqual({c["messages"][1]["content"] for c in self.server.calls},
                         {q["question"] for q in screen.questions()})
        self.assertFalse(any(r["correct"] for r in report["results"]))

    def test_dashboard_only_counts_returned_answers_and_validates_retry_history(self):
        self.file = self.folder / "math-report.json"
        self.assertEqual(self.check(wire("No final answer"), wire("FINAL: -1"),
                                    wire("Incomplete", finish="length"), items=[1,2]), 2)
        snapshot = dashboard_benchmarks.snapshot(self.folder)
        self.assertFalse(snapshot["warnings"])
        run, = snapshot["local"]
        self.assertEqual((run["attempted"], run["answered"], run["unresolved"]), (2, 1, [1]))
        self.assertFalse(run["complete"])
        self.assertFalse((self.folder / dashboard_benchmarks.HISTORY).exists())
        self.assertEqual(self.check(wire("FINAL: 5"), items=[1,2], resume=True), 0)
        snapshot = dashboard_benchmarks.snapshot(self.folder)
        run, = snapshot["local"]
        self.assertTrue(run["complete"])
        self.assertEqual((run["retried"], run["first_pass_correct"], run["correct"]), (1,1,2))
        self.assertNotIn("FINAL:", json.dumps(snapshot))
        data = self.read()
        data["results"][0]["attempts"].pop()
        self.file.write_text(json.dumps(data), encoding="utf-8")
        snapshot = dashboard_benchmarks.snapshot(self.folder)
        self.assertFalse(snapshot["local"])
        self.assertTrue(snapshot["warnings"])

    def test_context_error_does_not_skip_the_next_question(self):
        original = screen._request
        def unavailable(question, *args):
            if question == screen.questions()[0]["question"]:
                raise ValueError("Context cannot fit.")
            return original(question, *args)
        with patch.object(screen, "_request", side_effect=unavailable):
            self.assertEqual(self.check(wire("FINAL: -1"), items=[1,2]), 2)
        report = self.read()
        self.assertEqual(report["unresolved"], [1])
        self.assertTrue(report["results"][1]["correct"])

    def test_incomplete_transport_and_non_display_content_never_earn_credit(self):
        for invalid in (wire("FINAL: 5")[:-15], wire("FINAL: 5", finish=None),
                        wire("<think>hidden"), wire("There is no FINAL line"), b"data: {}\n\n",
                        b'data: {"error":1}\n\n', b""):
            with self.subTest(prefix=invalid[:8]):
                self.assertEqual(self.check(invalid, invalid), 2)
                report = self.read()
                self.assertFalse(report["complete"])
                self.assertEqual((report["attempted"],report["answered"],report["unresolved"]), (1,0,[1]))
                result, = report["results"]
                self.assertIsNone(result["got"])
                self.assertFalse(result["correct"])
                self.assertEqual(result["response"], "")
                self.assertEqual(len(result["attempts"]), 2)
        self.assertEqual(self.check(), 2)
        self.assertEqual(self.read()["results"][0]["status"], "unavailable")

    def test_direct_json_recovery(self):
        self.assertEqual(self.check(wire("FINAL: 5"), wire('{"answer":5}'), direct=True, tokens=None), 0)
        report = self.read()
        row, = report["results"]
        self.assertEqual((row["limit"], row["got"]), (16, 5))
        self.assertEqual([a["max_tokens"] for a in self.server.calls], [16,64])
        self.assertTrue(all("json_schema" in a for a in self.server.calls))

    def test_adaptive_recovery_keeps_formulas_and_never_echoes_the_draft(self):
        self.assertEqual(self.check(wire("untrusted draft",finish="length"), wire("Work\nFINAL: 7"),
                                    tokens=None, items=[7]), 0)
        row, = self.read()["results"]
        self.assertEqual(row["got"], 7)
        first, retry = self.server.calls
        self.assertTrue(first["chat_template_kwargs"]["enable_thinking"])
        self.assertFalse(retry["chat_template_kwargs"]["enable_thinking"])
        self.assertGreater(retry["max_tokens"], first["max_tokens"])
        self.assertIn("Real analysis", retry["messages"][0]["content"])
        self.assertNotIn("untrusted draft", str(retry))
        self.assertEqual(first["messages"][1], retry["messages"][1])

    def test_resume_after_failed_response_and_preserve_first_failure(self):
        self.assertEqual(self.check(wire("FINAL: 9"), wire("unfinished"), items=[1,2]), 2)
        before = self.read()
        self.assertEqual(before["unresolved"], [2])
        self.assertEqual(self.check(wire("FINAL: -1"), items=[1,2], resume=True), 0)
        self.assertEqual(len(self.server.calls), 1)
        after = self.read()
        self.assertEqual(before["results"][0], after["results"][0])
        self.assertEqual([a["status"] for a in after["results"][1]["attempts"]],
                         ["unscorable","unavailable","returned"])
        self.assertEqual(after["first_pass_correct"], 0)
        self.assertEqual(self.check(items=[1,2], resume=True), 0)
        self.assertFalse(self.server.calls)
        self.assertEqual(self.read(), after)

    def test_resume_rejects_incompatible_settings_corruption_and_legacy_file(self):
        self.assertEqual(self.check(), 2)
        prior = self.file.read_bytes()
        for change in ({"items":[2]}, {"tokens":384}, {"parallel":2}, {"backend":"metal"}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "identity"):
                self.check(resume=True, **change)
            self.assertEqual(self.file.read_bytes(), prior)
        self.version = "version: changed"
        with self.assertRaisesRegex(ValueError, "identity"):
            self.check(resume=True)
        self.version = "version: test"
        for report in ({"complete":False, "results":[]}, {"protocol":"unknown"},
                       dict(self.read(),sha256="0"*64), dict(self.read(), complete=True)):
            content = json.dumps(report)
            self.file.write_text(content, encoding="utf-8")
            with self.assertRaises(ValueError):
                self.check(resume=True)
            self.assertEqual(self.file.read_text(encoding="utf-8"), content)
            self.assertFalse(self.server.calls)

    def test_recheck_score_and_submissions_even_with_recomputed_hash(self):
        self.assertEqual(self.check(wire("FINAL: 5")), 0)
        for field, value in [("got",4),("correct",False),("id",True),("response","FINAL: 6"),
                             ("attempts",[]),("finish","length"),("status","cutoff")]:
            report = self.read()
            report["results"][0][field] = value
            del report["report_sha256"]
            report["report_sha256"] = screen._digest(report)
            with self.subTest(field=field), self.assertRaises(ValueError):
                screen.validate_report(report)

    def test_interruption_stops_process_before_wait_and_resumes_untouched_question(self):
        done = threading.Event()
        self.addCleanup(done.set)
        original = screen.measure
        def block(question, *args):
            if question == screen.questions()[1]["question"]:
                done.wait(5)
                return None
            return original(question, *args)
        def interrupt(futures):
            yield next(iter(futures))
            raise KeyboardInterrupt
        def stop():
            self.stop()
            done.set()
        self.proc.terminate.side_effect = stop
        with patch.object(screen, "measure", side_effect=block), \
                patch.object(screen.concurrent.futures, "as_completed", interrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.check(wire("FINAL: 0"), items=[1,2])
        self.proc.terminate.assert_called_once()
        self.assertTrue(done.is_set())
        previous = self.read()
        self.assertEqual((previous["attempted"],previous["answered"],previous["unresolved"]), (1,1,[2]))
        self.assertEqual(self.check(wire("FINAL: -1"), items=[1,2], resume=True), 0)
        self.assertEqual(len(self.server.calls), 1)
        self.assertEqual(previous["results"][0], self.read()["results"][0])

    def test_replace_failure_preserves_last_checkpoint(self):
        self.assertEqual(self.check(wire("FINAL: 5")), 0)
        before = self.file.read_bytes()
        with patch.object(Path,"replace",side_effect=OSError), self.assertRaises(OSError):
            self.check()
        self.proc.terminate.assert_called()
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(list(self.folder.iterdir()), [self.file])


if __name__ == "__main__":
    unittest.main()
