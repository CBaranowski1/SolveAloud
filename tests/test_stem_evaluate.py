"""Checks for SolveAloud's held-out scoring, comparison and launch gate. No models required."""
import sys
import tempfile
from pathlib import Path
from unittest import TestCase,main
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"stem"))
import evaluate as ev


class EvaluationTests(TestCase):
    def setUp(self):
        self.rows,_ = ev.load_questions()
        self.good = [str(x["expected"]) for x in self.rows]

    def test_parser(self):
        self.assertEqual(ev.parse("A 6 kg body.\nFINAL: −20\n\n"), "-20")
        self.assertEqual(ev.parse("FINAL: 1.2e+3"),"1.2e+3")
        for value in ("72","FINAL: 5/6","FINAL: 5 kg","FINAL: 5\nExplanation","FINAL: 1+2",
                      "FINAL: __import__('os')","FINAL: nan","FINAL: 1e999999","46\n",None):
            self.assertIsNone(ev.parse(value))

    def test_exact_score(self):
        self.assertEqual(ev.score(self.rows,self.good)["correct"],45)
        bad = self.good.copy()
        bad[0] = None
        bad[1] = "20.00000000001"
        bad[2] = "6e0"
        result = ev.score(self.rows,bad)
        self.assertEqual(result["correct"],43)
        self.assertEqual(result["domains"]["math"]["errors"][0]["id"],1)
        with self.assertRaises(ev.Problem):
            ev.score(self.rows,bad[:-1])

    def test_promotion_rule(self):
        prior = self.good.copy()
        prior[0] = "-123456"
        self.assertFalse(ev.compare(self.rows,prior,self.good)["passed"])
        prior[1] = "-123456"
        self.assertTrue(ev.compare(self.rows,prior,self.good)["passed"])
        prior[2] = "-123456"
        proposed = self.good.copy()
        proposed[6] = "-123456"
        result = ev.compare(self.rows,prior,proposed)
        self.assertEqual(result["delta_correct"],2)
        self.assertFalse(result["passed"])

    def test_approval_integrity(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(ev,"APPROVAL",Path(folder)/"approval.json"), patch.object(ev,"REPORT",Path(folder)/"report.json"):
            prior = self.good.copy()
            prior[:2] = ["-123456"]*2
            identity = {"model_sha256":ev.tutor.DIGEST,"adapter_sha256":"synthetic"}
            result = ev.compare(self.rows,prior,self.good)
            ev.write_json(ev.REPORT,{"identity":identity,"results":result})
            with self.assertRaises(ev.Problem):
                ev.check_approval(identity,self.rows)
            ev.write_json(ev.APPROVAL,ev.approval_for(identity))
            ev.check_approval(identity,self.rows)
            with self.assertRaises(ev.Problem):
                ev.check_approval(dict(identity,adapter_sha256="changed"),self.rows)
            ev.REPORT.write_bytes(ev.REPORT.read_bytes()+b" ")
            with self.assertRaises(ev.Problem):
                ev.check_approval(identity,self.rows)

    def test_decoding(self):
        query = ev.payload("How many?")
        self.assertEqual(query["temperature"],0)
        self.assertEqual(query["seed"],ev.SEED)
        self.assertEqual(query["messages"][-1]["content"],"How many?")
        with patch.object(ev.tutor,"request",return_value=(200,b'{"choices":[{"finish_reason":"length"}]}')):
            self.assertIsNone(ev.ask("abc","test"))

    def test_adapter_check(self):
        with patch.object(ev.tutor,"request",return_value=(200,b'[]')):
            ev.verify_lora("abc",None)
            with self.assertRaises(ev.Problem):
                ev.verify_lora("abc",Path("fake.gguf"))


if __name__=="__main__":
    main()
