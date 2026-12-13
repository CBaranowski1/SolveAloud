"""An adapter must finish both sides of the numeric comparison before approval."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stem import evaluate as ev


def response(text, finish="stop"):
    return 200, json.dumps({"choices":[{"finish_reason": finish, "message":{"content":text}}]})


class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.rows, _ = ev.load_questions()
        self.answers = [str(row["expected"]) for row in self.rows]

    def test_only_visible_finished_numbers_count(self):
        for sample in [response("FINAL: 144", "length"), response("FINAL: 144", "timeout"),
                       response("<think>FINAL: 144</think>"), response("<think>malformed\nFINAL: 144"),
                       response(""), response(None), response("FINAL: 0\nFINAL: 144"),
                       (200,b'{"choices":[]}'), (200,b'{"choices":[{},{}]}'), (200,b'{'),
                       (200,b'{"choices":[null]}'), (200,b'{"choices":false}'), (429,b''), (503,b'')]:
            with self.subTest(sample=sample), patch.object(ev.tutor,"request",return_value=sample):
                self.assertIsNone(ev.ask("test","question"))
        with patch.object(ev.tutor,"request",return_value=response("<think>FINAL: 1</think>\nFINAL: 144")):
            self.assertEqual(ev.ask("test","question"), "144")
        with patch.object(ev.tutor,"request",return_value=(401,b'')), self.assertRaises(ev.Problem):
            ev.ask("test","question")

    def test_only_missing_slots_retried_on_both_servers(self):
        for adapter in (None, Path("candidate.gguf")):
            ids = []
            engine = MagicMock()
            engine.poll.return_value = None
            replies = [response("FINAL: 144","length"), response("FINAL: 144"),
                       response("FINAL: 999"), TimeoutError(), response(""), response("FINAL: 45")]
            with self.subTest(adapter=adapter), redirect_stdout(io.StringIO()), \
                    patch.object(ev.tutor,"server_command"), patch.object(ev.tutor,"ready"), \
                    patch.object(ev.tutor,"start_engine",return_value=(engine,"key")), \
                    patch.object(ev,"verify_lora"), patch.object(ev.tutor,"request",side_effect=replies) as calls:
                numbers = ev.measure(self.rows[:4],"server","model","",{}, {},adapter,retry_ids=ids)
                self.assertEqual(numbers, ["144","999",None,"45"])
                self.assertEqual(ids, [1,3])
                requests = [call.args[2] for call in calls.call_args_list]
                self.assertEqual([r["max_tokens"] for r in requests], [256,1024,256,256,1024,256])
                for i in (0,3):
                    self.assertEqual(dict(requests[i],max_tokens=1024), requests[i+1])
                for payload, item in zip(requests, [0,0,1,2,2,3]):
                    self.assertEqual(payload["messages"][-1], {"role":"user","content":self.rows[item]["question"]})
                engine.terminate.assert_called_once()

    def test_missing_results_block_both_direct_and_replayed_approvals(self):
        for i in (0,1):
            base = self.answers.copy()
            base[:3] = ["-123456"]*3
            candidate = self.answers.copy()
            (base,candidate)[i][0] = None
            result = ev.compare(self.rows,base,candidate)
            self.assertGreaterEqual(result["delta_correct"],2)
            self.assertFalse(result["lost_ids"])
            self.assertFalse(result["passed"])
            # Even an old report with a matching digest and a passing flag must fail on replay.
            result["passed"] = True
            identity = {"model_sha256":ev.tutor.DIGEST}
            with tempfile.TemporaryDirectory() as folder, \
                    patch.object(ev,"APPROVAL",Path(folder)/"approval.json"), \
                    patch.object(ev,"REPORT",Path(folder)/"report.json"):
                ev.write_json(ev.REPORT, {"identity":identity, "results":result})
                ev.write_json(ev.APPROVAL, ev.approval_for(identity))
                with self.assertRaises(ev.Problem):
                    ev.check_approval(identity,self.rows)

    def test_cli_saves_gaps_and_never_promotes_them(self):
        with ExitStack() as stack:
            root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
            model, adapter = root/"source.gguf", root/"candidate.gguf"
            for path in (model,adapter):
                path.write_bytes(b"GGUF fixture")
            stack.enter_context(patch.object(sys,"argv",["evaluate","--model",str(model),"--adapter",str(adapter)]))
            stack.enter_context(patch("socket.socket"))
            stack.enter_context(patch.multiple(ev, STORE=root, REPORT=root/"report.json",
                                               APPROVAL=root/"approval.json"))
            stack.enter_context(patch.multiple(ev.hardware, detect=lambda: {}, report=lambda *_: [],
                                              choose=lambda *_: "cpu"))
            stack.enter_context(patch.multiple(ev.tutor, executable=lambda *_: "server",
                inspect_server=lambda *_: " --lora ", command=lambda *_: "", verify=lambda *_: None))
            ev.APPROVAL.write_text("previous record",encoding="utf-8")

            def fixture(*args, retry_ids):
                if len(args) == 6:
                    retry_ids.extend([1,2])
                    return [None,None]+self.answers[2:]
                retry_ids.append(1)
                return self.answers.copy()

            messages = stack.enter_context(redirect_stdout(io.StringIO()))
            stack.enter_context(patch.object(ev,"measure",side_effect=fixture))
            self.assertEqual(ev.main(),2)
            self.assertFalse(ev.APPROVAL.exists())
            report = json.loads(ev.REPORT.read_text(encoding="utf-8"))
            self.assertFalse(report["results"]["passed"])
            self.assertIn("needs answers for questions [1, 2]",messages.getvalue())
            self.assertEqual(report["retry_ids"]["candidate"],[1])
            self.assertIsNone(report["first_predictions"]["candidate"][0])
            self.assertEqual(report["results"]["candidate"]["predictions"],self.answers)
            ev.validate_attempts(report)
            for ids in ([True], [1,1], [2], []):
                report["retry_ids"]["candidate"] = ids
                with self.assertRaises(ev.Problem):
                    ev.validate_attempts(report)

    def test_complete_retry_can_pass_only_with_a_consistent_attempt_record(self):
        base = self.answers.copy()
        base[:2] = ["-123456"]*2
        identity = {"model_sha256":ev.tutor.DIGEST}
        report = dict(identity=identity, results=ev.compare(self.rows,base,self.answers),
                      retry_ids={"baseline":[1],"candidate":[2]}, retry_max_tokens=1024,
                      first_predictions={"baseline":base.copy(),"candidate":self.answers.copy()})
        report["first_predictions"]["baseline"][0] = None
        report["first_predictions"]["candidate"][1] = None
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(ev,"APPROVAL",Path(folder)/"approval.json"), \
                patch.object(ev,"REPORT",Path(folder)/"report.json"):
            ev.write_json(ev.REPORT,report)
            ev.write_json(ev.APPROVAL,ev.approval_for(identity))
            ev.check_approval(identity,self.rows)
            report["first_predictions"]["baseline"][1] = self.answers[1]
            ev.write_json(ev.REPORT,report)
            ev.write_json(ev.APPROVAL,ev.approval_for(identity))
            with self.assertRaises(ev.Problem):
                ev.check_approval(identity,self.rows)


if __name__ == "__main__":
    unittest.main()
