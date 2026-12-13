"""Offline checks for the full Qwen4 regression workflow and scoring boundaries."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stem import completion_screen as screen


def reply(content, stop="eos", **metadata):
    return 200, json.dumps(dict(content=content, stop_type=stop, **metadata))


class CompletionScreen(unittest.TestCase):
    def test_frozen_banks_and_prompts(self):
        self.assertEqual(screen.bank("numeric"), screen.bank("worked"))
        for mode, count, limits in [("numeric",32,(24,48)), ("stem",45,(24,48)),
                                    ("worked",32,(1024,2048)), ("graduate",8,(1536,2048))]:
            rows = screen.bank(mode)
            self.assertEqual(len(rows), count)
            self.assertEqual(len({item["id"] for item in rows}), count)
            for row in rows:
                for retry in (False,True):
                    payload = screen.payload(row["question"], mode, retry)
                    self.assertEqual(payload["n_predict"], limits[retry])
                    self.assertEqual(payload["seed"], 1729)
                    self.assertEqual(payload["temperature"], 0)
                    self.assertFalse(payload["cache_prompt"])
                    self.assertEqual("grammar" in payload, mode in ("numeric","stem"))
                    self.assertIn("<|im_start|>user\n"+row["question"]+"<|im_end|>", payload["prompt"])
                    self.assertTrue(payload["prompt"].endswith("<think>\n\n</think>\n\n"))
                    if "solution" in row:
                        self.assertNotIn(row["solution"], payload["prompt"])
                    if "source" in row:
                        self.assertNotIn(row["source"], payload["prompt"])

    def test_retries_only_non_returns_without_any_grader_data(self):
        rows = [dict(id=1, question="Question one", expected=912345678, solution="SECRET SOLUTION",
                     topic="SECRET TOPIC", source="SECRET SOURCE")]
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(output), \
                patch.object(screen, "bank", return_value=rows), \
                patch.object(screen.tutor, "request", side_effect=[
                    reply("PRIVATE DRAFT\nFINAL: 912345678", "limit"), reply("Visible steps.\nFINAL: 1")
                ]) as requests:
            self.assertTrue(screen.run_bank("session-key", "worked", Path(folder)))
            report = (Path(folder)/"worked.jsonl").read_text()
        self.assertEqual(requests.call_count,2)
        for i, req in enumerate(requests.call_args_list):
            self.assertEqual(req.args[:2], ("/completion", "session-key"))
            self.assertEqual(req.args[2], screen.payload("Question one", "worked", bool(i)))
            for marker in ("912345678","SECRET","PRIVATE DRAFT"):
                self.assertNotIn(marker, str(req.args[2]))
        for marker in ("session-key", "912345678", "SECRET", "PRIVATE DRAFT"):
            self.assertNotIn(marker, output.getvalue()+report)
        record = json.loads(report)
        self.assertFalse(record["correct"])
        self.assertEqual([a["status"] for a in record["attempts"]], ["cutoff","returned"])
        self.assertNotIn("got",record["attempts"][0])
        self.assertEqual(record["attempts"][1]["got"],1)

    def test_a_wrong_number_is_final_and_exact_scoring_is_separate(self):
        with patch.object(screen.tutor,"request",return_value=reply("2.000001","word")) as requests:
            attempts = screen.measure("key","stem","What number?")
        requests.assert_called_once()
        self.assertEqual(attempts[0]["status"],"returned")
        self.assertFalse(screen.score({"id":1,"expected":2},attempts)["correct"])
        self.assertTrue(screen.score({"id":1,"expected":2.000001},attempts)["correct"])
        self.assertNotIn("answer", attempts[0])

    def test_proof_requires_independent_grading_and_excludes_hidden_text(self):
        packet = reply("<think>HIDDEN</think>Visible proof.\n<analysis>HIDDEN</analysis>",reasoning_content="HIDDEN")
        with patch.object(screen.tutor,"request",return_value=packet):
            attempts = screen.measure("key","graduate","Prove this.")
        record = screen.score({"id":"M3"}, attempts)
        self.assertNotIn("correct",record)
        self.assertNotIn("HIDDEN",json.dumps(record))
        self.assertEqual(attempts[0]["status"],"returned")
        self.assertEqual(attempts[0]["answer"],"Visible proof.")
        self.assertIsNone(attempts[0]["got"])

    def test_incomplete_or_invalid_generations_never_count_as_answers(self):
        for mode, packet, status in [
                ("numeric",reply("3","limit"),"cutoff"),
                ("worked",reply("work\nFINAL: 3",truncated=True),"cutoff"),
                ("graduate",reply("A partial proof",None),"interrupted"),
                ("graduate",reply("   "),"invalid"),
                ("graduate",reply("<think>partial"),"invalid"),
                ("graduate",reply("<think>only hidden</think>"),"invalid"),
                ("graduate",reply("<|im_start|>assistant"),"invalid"),
                ("graduate",reply(None),"invalid"),
                ("worked",reply("FINAL: 3"),"unscorable"),
                ("worked",reply("work\nFINAL: 3 kg"),"unscorable"),
                ("stem",reply("3+0"),"unscorable"),
                ("numeric",reply("3.0"),"unscorable"),
                ("numeric",(200,b'{'),"invalid"),
                ("numeric",(500,b'backend message'),"http_error")]:
            with self.subTest(mode=mode,packet=packet), patch.object(screen.tutor,"request",return_value=packet) as req:
                attempts = screen.measure("key",mode,"Example")
                self.assertEqual(req.call_count,2)
                self.assertEqual([a["status"] for a in attempts],[status,status])
                for item in attempts:
                    self.assertNotIn("answer",item)
                    self.assertNotIn("got",item)
                self.assertFalse(screen.score({"id":1,"expected":3},attempts)["correct"])

    def test_no_early_exit_or_silent_success_after_network_loss(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as log, \
                patch.object(screen.tutor,"request",side_effect=TimeoutError("private details")):
            self.assertFalse(screen.run_bank("key","numeric",Path(folder)))
            path = Path(folder)/"numeric.jsonl"
            records = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual(sorted(row["id"] for row in records),list(range(1,33)))
            for row in records:
                self.assertEqual([a["status"] for a in row["attempts"]],["unavailable"]*2)
                self.assertFalse(row["correct"])
            self.assertNotIn("private details", log.getvalue())
            total = json.loads(log.getvalue().split("SOLVEALOUD_TOTAL ")[1])
            self.assertEqual(total,dict(suite="numeric",total=32,returned=0,correct=0))
            with self.assertRaises(FileExistsError):
                screen.run_bank("key","numeric",Path(folder))

    def test_cli_attempts_both_numeric_banks_and_fails_if_either_has_gaps(self):
        with ExitStack() as stack:
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
            file = folder/"fixture"
            file.touch()
            opt = SimpleNamespace(suite="numbers",out=folder/"out",server=file,model=file)
            proc = MagicMock()
            proc.poll.return_value = None
            stack.enter_context(patch.object(screen.tutor,"PORT",0))
            stack.enter_context(patch.multiple(screen.tutor, verify=lambda *_: None, ready=lambda *_: None,
                inspect_server=lambda *_: "", start_engine=lambda *a,**kw: (proc, "key"),
                server_command=lambda *_: ["server","--parallel","1","--ctx-size","1"]))
            check = stack.enter_context(patch.object(screen.evaluate,"verify_lora"))
            run = stack.enter_context(patch.object(screen,"run_bank",side_effect=[False,True]))
            with self.assertRaisesRegex(SystemExit,"Unresolved"):
                screen.run(opt)
            self.assertEqual(run.call_args_list,[call("key","stem",opt.out),call("key","numeric",opt.out)])
            check.assert_called_once_with("key",None)
            proc.terminate.assert_called_once()

    def test_log_chunks_reconstruct_visible_work_without_workflow_commands(self):
        record = dict(suite="graduate",id="H4",answer="∫"*500+"\n::warning::example\n")
        with redirect_stdout(io.StringIO()) as stream:
            screen.emit(record)
        rows = stream.getvalue().splitlines()
        self.assertGreater(len(rows),1)
        raw = ""
        for line in rows:
            self.assertTrue(line.startswith("SOLVEALOUD_ROW "))
            suite, item, offset, chunk = json.loads(line.split(" ",1)[1])
            self.assertEqual((suite,item,offset),("graduate","H4",len(raw)))
            raw += chunk
        self.assertEqual(json.loads(raw),record)


if __name__ == "__main__":
    unittest.main()
