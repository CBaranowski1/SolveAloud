"""Exercise the report formats and offline score history without running a model."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dashboard_benchmarks as benchmarks
from stem import evaluate, math_check

PRIVATE = "Do not publish this explanation or file name"


def math_report(ids=(1, 2), answers=("right", "wrong"), mode="adaptive tutor"):
    bank = math_check.questions()
    tokens = {"integer only": 16, "short explanation": 192, "adaptive tutor": None}[mode]
    results = []
    for i, outcome in zip(ids, answers):
        row = bank[i - 1]
        correct = outcome == "right"
        value = row["expected"] if correct else -123456 if outcome == "wrong" else None
        response = (json.dumps({"answer": value}) if mode == "integer only" else
                    f"{PRIVATE}\nFINAL: {value}")
        results.append(dict(id=i, topic=row["topic"], expected=row["expected"], got=value,
                            response=response, correct=correct, total_s=3.75, first_text_s=0.75,
                            limit=tokens or 2048, topics_loaded=[], thinking=False,
                            finish="length" if outcome == "truncated" else "stop"))
    return dict(model=evaluate.tutor.MODEL, sha256=evaluate.tutor.DIGEST, quantization="Q4_K_M",
                question_sha256=evaluate.digest(math_check.BANK), backend="cpu",
                max_tokens=tokens, parallel=1, format=mode, items=list(ids),
                complete=len(results) == len(ids), results=results, topics=math_check.summary(results))


def paired_report(misses=(1, 2), adapter="e"):
    rows, digest = evaluate.load_questions()
    prompt = hashlib.sha256(json.dumps(evaluate.payload(""), sort_keys=True).encode()).hexdigest()
    identity = dict(model_sha256=evaluate.tutor.DIGEST, heldout_sha256=digest, adapter_sha256=adapter * 64,
                    prompt_sha256=prompt, template_sha256=evaluate.digest(evaluate.tutor.CHAT_TEMPLATE))
    original = [str(row["expected"]) for row in rows]
    candidate = original.copy()
    original[:2] = ["-123456", "-123456"]
    for i in misses:
        candidate[i] = "-123456"
    return dict(identity=identity, model=evaluate.tutor.MODEL, backend="cpu", seed=evaluate.SEED,
                seconds=12.5, system_prompt=evaluate.PROMPT, temperature=0, scope=PRIVATE,
                results=evaluate.compare(rows, original, candidate))


class DashboardBenchmarkTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        env = patch.dict(os.environ, SOLVEALOUD_HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        self.math = self.home / "math-report.json"
        self.stem = self.home / "stem" / "report.json"
        self.cache = self.home / benchmarks.HISTORY

    def write(self, path, data, at=1750000000):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        os.utime(path, (at, at))

    def test_published_scores_stay_separate_and_have_sources(self):
        snapshot = benchmarks.snapshot()
        for key in ("local", "warnings", "trends"):
            self.assertEqual(snapshot[key], [])
        self.assertFalse(self.cache.exists())
        scores = {row["id"]: row for row in snapshot["published"]}
        self.assertEqual(len(scores), 8)
        for row in scores.values():
            self.assertTrue(row["url"].startswith(benchmarks.REPO))
            self.assertEqual(row["correct"], sum(d["correct"] for d in row["domains"]))
            self.assertEqual(row["total"], sum(d["total"] for d in row["domains"]))
        worked = scores["rerun-worked"]
        self.assertEqual((worked["attempted"], worked["answered"], worked["retried"],
                          worked["first_pass_correct"], worked["correct"]), (32, 32, 2, 19, 21))
        self.assertTrue(worked["complete"])
        self.assertTrue(worked["guide"].endswith("/MATH-SOLUTIONS.md"))
        self.assertEqual((scores["rerun-numeric"]["answered"], scores["rerun-stem"]["answered"]), (32, 45))
        self.assertEqual((scores["rerun-numeric"]["correct"], scores["rerun-stem"]["correct"]), (4, 38))
        proof = scores["rerun-graduate"]
        self.assertEqual((proof["answered"], proof["correct"], proof["partial"]), (8, 2, 4))
        for key in ("attempts", "question", "answer", "review"):
            self.assertNotIn('"'+key+'":', json.dumps(snapshot))
        paired = scores["paired-numeric"]
        self.assertEqual((paired["correct"], paired["total"], paired["seconds"]), (38, 45, 624.27))
        adapter = paired["candidate"]
        self.assertEqual((adapter["correct"], adapter["gained"], adapter["lost"]), (39, 2, 1))
        self.assertFalse(adapter["passed"])
        grad = scores["graduate-math"]
        self.assertEqual((grad["correct"], grad["partial"], grad["invalid"], grad["total"]), (3, 4, 1, 8))
        self.assertFalse(grad["complete"])
        self.assertEqual(scores["adaptive-pilot"]["correct"], 2)
        short = scores["short-run"]
        self.assertEqual((short["correct"], short["truncated"], short["attempted"], short["total"]),
                         (3, 21, 24, 32))
        self.assertFalse(short["complete"])
        with patch.object(benchmarks, "DOCS", self.home):
            self.write(self.home / "math-results.json", {"short_run": PRIVATE})
            broken = benchmarks.snapshot()
            self.assertEqual(len(broken["warnings"]), 3)
            self.assertNotIn(PRIVATE, json.dumps(broken))

    def test_corrupt_rerun_never_becomes_a_published_score(self):
        def suite():
            data = json.loads((ROOT / "docs/rerun-results.json").read_text(encoding="utf-8"))
            return data["suites"]["worked"]

        for mutate in (lambda r: r["items"].pop(),
                       lambda r: r["items"][1].update(id=1),
                       lambda r: r["items"][0].update(correct=False),
                       lambda r: r["items"][0]["attempts"][-1].update(got=0),
                       lambda r: r["items"][0]["attempts"][-1].update(answer="FINAL: 5"),
                       lambda r: r.update(questions_sha256="0"*64),
                       lambda r: r["summary"].update(correct=32)):
            data = suite()
            mutate(data)
            with self.assertRaises(benchmarks.BAD_REPORT):
                benchmarks._rerun("worked", data)

    def test_partial_and_invalid_results_do_not_become_incorrect_or_finished(self):
        self.write(self.math, math_report((1, 2, 3, 4), ("right", "truncated", "invalid")))
        run, = benchmarks.snapshot()["local"]
        self.assertEqual((run["correct"], run["truncated"], run["invalid"]), (1, 1, 1))
        self.assertEqual((run["attempted"], run["total"], run["complete"]), (3, 4, False))
        self.assertEqual(run["median_s"], 3.75)
        self.assertFalse(self.cache.exists())

    def test_match_only_same_protocol_and_hide_answers(self):
        self.write(self.math, math_report())
        benchmarks.record_completed(self.math)
        self.assertTrue(self.cache.exists())
        stamp = self.cache.stat().st_mtime_ns
        self.write(self.math, math_report(), 1750000010)  # Same file, copied again.
        self.assertFalse(benchmarks.snapshot()["trends"])
        self.assertEqual(self.cache.stat().st_mtime_ns, stamp)
        for i, modified in enumerate([math_report((3, 7)), math_report(mode="integer only"),
                                      math_report(mode="short explanation"),
                                      dict(math_report(), backend="metal")]):
            self.write(self.math, modified, 1750000020 + i)
            self.assertFalse(benchmarks.snapshot()["trends"])
        self.write(self.math, math_report(answers=("right", "right")), 1750000030)
        snapshot = benchmarks.snapshot()
        self.assertEqual(snapshot["warnings"], [])
        trend, = snapshot["trends"]
        self.assertEqual(trend["delta_pp"], 50.0)
        self.assertEqual([p["percent"] for p in trend["points"]], [50.0, 100.0])
        for body in (self.cache.read_text(), json.dumps(snapshot)):
            self.assertNotIn(PRIVATE, body)
            self.assertNotIn("-123456", body)
            self.assertNotIn(str(self.home), body)

    def test_paired_score_and_no_approval_or_raw_outputs(self):
        self.write(self.stem, paired_report())
        run, = benchmarks.snapshot()["local"]
        self.assertEqual(run["correct"], 43)
        self.assertEqual(run["invalid"], 0)
        self.assertEqual(run["candidate"]["gained"], 1)
        self.assertEqual(run["candidate"]["lost"], 1)
        self.write(self.stem, paired_report((), adapter="b"), 1750000100)
        self.assertFalse(benchmarks.snapshot()["trends"])
        self.write(self.stem, paired_report(()), 1750000200)
        snapshot = benchmarks.snapshot()
        self.assertTrue(snapshot["local"][0]["candidate"]["passed"])
        self.assertFalse((self.stem.parent / "approval.json").exists())
        scores = {x["variant"]: x["delta_pp"] for x in snapshot["trends"]}
        self.assertEqual(scores, {"original": 0.0, "candidate": 4.44})
        for body in (self.cache.read_text(), json.dumps(snapshot)):
            self.assertNotIn(PRIVATE, body)
            self.assertNotIn(evaluate.load_questions()[0][0]["question"], body)
            self.assertNotIn("predictions", body)

    def test_legacy_completion_flag_does_not_hide_unanswered_items(self):
        self.write(self.math, math_report(answers=("truncated", "right")))
        run, = benchmarks.snapshot()["local"]
        self.assertEqual((run["complete"], run["answered"], run["unresolved"]), (False, 1, [1]))
        self.assertFalse(self.cache.exists())

    def test_missing_prediction_in_either_pass_blocks_approval_and_history(self):
        for variant in ("baseline", "candidate"):
            data = paired_report(())
            report = data["results"]
            report[variant]["predictions"][0] = None
            data["results"] = evaluate.compare(evaluate.load_questions()[0],
                                               report["baseline"]["predictions"],
                                               report["candidate"]["predictions"])
            self.write(self.stem, data)
            run, = benchmarks.snapshot()["local"]
            self.assertFalse(run["complete"])
            self.assertFalse(run["candidate"]["passed"])
            self.assertEqual((run if variant == "baseline" else run["candidate"])["unresolved"], [1])
            self.assertFalse(self.cache.exists())

    def test_reject_inconsistent_math(self):
        for field, value in [("sha256", "x"), ("question_sha256", "x"), ("model", PRIVATE),
                             ("complete", 1), ("backend", PRIVATE), ("items", [True, 2]),
                             ("items", [1, 1]), ("topics", {}), ("parallel", 3)]:
            self.write(self.math, dict(math_report(), **{field: value}))
            self.assertFalse(benchmarks.snapshot()["local"], field)
        for field, value in [("got", True), ("correct", 1), ("expected", -123456), ("topic", PRIVATE),
                             ("total_s", float("nan")), ("response", "FINAL: 900"), ("id", 2)]:
            data = math_report()
            data["results"][0][field] = value
            self.write(self.math, data)
            self.assertFalse(benchmarks.snapshot()["local"], field)
        self.assertFalse(self.cache.exists())

    def test_reject_forged_comparison(self):
        for key in ("prompt_sha256", "template_sha256", "model_sha256", "heldout_sha256", "adapter_sha256"):
            data = paired_report()
            data["identity"][key] = "bad"
            self.write(self.stem, data)
            self.assertFalse(benchmarks.snapshot()["local"], key)
        for key, value in [("passed", True), ("lost_ids", []), ("baseline", {"predictions": [PRIVATE] * 45}),
                           ("candidate", {"predictions": [None]})]:
            data = paired_report()
            data["results"][key] = value
            self.write(self.stem, data)
            self.assertFalse(benchmarks.snapshot()["local"], key)
        self.assertFalse(self.cache.exists())

    def test_corrupt_files_are_isolated(self):
        self.write(self.stem, paired_report())
        self.write(self.cache, {"points": [PRIVATE], "checksum": "invalid"})
        for content in (b"\xff", b"{", b"[]", b'{"items":[],"items":[]}', b"[" * 8000, b"0" * 4200000):
            self.math.write_bytes(content)
            result = benchmarks.snapshot()
            self.assertEqual(len(result["warnings"]), 2)
            self.assertEqual([r["id"] for r in result["local"]], ["stem"])
            self.assertNotIn(PRIVATE, json.dumps(result))
        self.assertIn(PRIVATE, self.cache.read_text())

    def test_no_following_symlinks(self):
        actual = self.home / "actual.json"
        self.write(actual, math_report())
        try:
            self.math.symlink_to(actual)
            self.cache.symlink_to(actual)
        except OSError:
            self.skipTest("Symbolic links unavailable")
        saved = actual.read_bytes()
        result = benchmarks.snapshot()
        self.assertEqual(len(result["warnings"]), 2)
        self.assertFalse(result["local"])
        self.assertEqual(actual.read_bytes(), saved)

    def test_history_has_a_hard_bound(self):
        with patch.object(benchmarks, "MAX_POINTS", 3):
            for i in range(5):
                data = math_report()
                data["results"][0]["total_s"] += i
                self.write(self.math, data, 1750000000 + i)
                benchmarks.record_completed(self.math)
            self.assertEqual(len(json.loads(self.cache.read_text())["points"]), 3)
            self.assertEqual(benchmarks.snapshot()["trends"][0]["points"][0]["at"], 1750000002)

    def test_history_rejects_invalid_metrics_even_with_an_updated_checksum(self):
        self.write(self.math, math_report())
        benchmarks.record_completed(self.math)
        original = json.loads(self.cache.read_text())
        for key, value in [("mode", PRIVATE), ("correct", 500), ("variant", PRIVATE), ("total", 0)]:
            fake = [dict(original["points"][0], **{key: value})]
            self.write(self.cache, dict(points=fake, checksum=benchmarks._digest(fake)))
            snapshot = benchmarks.snapshot()
            self.assertTrue(snapshot["warnings"])
            self.assertFalse(snapshot["trends"])
            self.assertNotIn(PRIVATE, json.dumps(snapshot))

    def test_both_report_writers_capture_history_with_dashboard_closed(self):
        # Use the real report writers and scoring code with synthetic model responses.
        model = self.home / "model.gguf"
        adapter = self.home / "head.gguf"
        for path in (model, adapter):
            path.write_bytes(b"GGUF fixture")
        cmd = ["llama-server", "--parallel", "1", "--ctx-size", "16384"]
        args = SimpleNamespace(items=[1, 2], tokens=None, parallel=1, model=str(model),
                               server=None, output=str(self.math), backend="cpu")
        rows, _ = evaluate.load_questions()
        numbers = [str(row["expected"]) for row in rows]
        with contextlib.ExitStack() as stack:
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            stack.enter_context(patch("socket.socket"))
            stack.enter_context(patch.multiple(evaluate.hardware, detect=lambda: {},
                                              report=lambda *_: [], choose=lambda *_: "cpu"))
            stack.enter_context(patch.multiple(evaluate.tutor, executable=lambda *_: "llama-server",
                                              inspect_server=lambda *_: " --lora ", command=lambda *_: "",
                                              verify=lambda *_: None, get_model=lambda *_: None,
                                              server_command=lambda *a, **kw: cmd.copy(),
                                              start_engine=lambda *a, **kw: (MagicMock(), "fixture"),
                                              ready=lambda *_: None))
            stack.enter_context(patch.object(math_check, "REPORT", self.math))
            stack.enter_context(patch.object(math_check, "measure", side_effect=math_report()["results"]))
            math_check.run(args)
            self.assertEqual(len(json.loads(self.cache.read_text())["points"]), 1)
            stack.enter_context(patch.object(sys, "argv", ["evaluate", "--model", str(model),
                                                           "--adapter", str(adapter)]))
            stack.enter_context(patch.multiple(evaluate, STORE=self.stem.parent, REPORT=self.stem,
                                               APPROVAL=self.stem.parent / "approval.json"))
            stack.enter_context(patch.object(evaluate, "measure", side_effect=[numbers, numbers]))
            self.assertEqual(evaluate.main(), 0)
            self.assertEqual(len(json.loads(self.cache.read_text())["points"]), 3)
        snapshot = benchmarks.snapshot()
        self.assertEqual(snapshot["warnings"], [])
        self.assertEqual([r["correct"] for r in snapshot["local"]], [1, 45])

    def test_existing_lumen_reports_and_history_load_without_copying_or_reapproval(self):
        old = self.home / "Lumen"
        new = self.home / "SolveAloud"
        new.mkdir()
        math = old / "math-report.json"
        stem = old / "stem" / "report.json"
        self.write(math, math_report())
        paired = paired_report()
        # Pinned bytes of the original Lumen chat template.
        paired["identity"]["template_sha256"] = "ee425181b1e507c5c30a1bcc46000889050bea42318e22ad1c15ffc259f27ea4"
        self.write(stem, paired)
        before = (math.read_bytes(), stem.read_bytes())
        with patch.object(Path, "home", return_value=self.home), patch.dict(os.environ, SOLVEALOUD_HOME=""):
            snapshot = benchmarks.snapshot()
            self.assertEqual([run["correct"] for run in snapshot["local"]], [1, 43])
            history = (old / benchmarks.HISTORY).read_bytes()
            self.assertEqual(len(json.loads(history)["points"]), 3)
            benchmarks.snapshot()
            self.assertEqual((old / benchmarks.HISTORY).read_bytes(), history)
        self.assertFalse((stem.parent / "approval.json").exists())
        self.assertEqual((math.read_bytes(), stem.read_bytes()), before)
        self.assertEqual(list(new.iterdir()), [])

    def test_cli_report_and_approval_paths_respect_the_same_override(self):
        script = ("import json, os, sys; sys.path.insert(0, os.getcwd()); "
                  "from unittest.mock import patch; from pathlib import Path; "
                  "patch.object(Path,'home',return_value=Path(sys.argv[1])).start(); "
                  "from stem import math_check as m, evaluate as e; "
                  "print(json.dumps(list(map(str,[m.REPORT, e.REPORT, e.APPROVAL, e.TRAINED]))))")
        default = self.home / "SolveAloud"
        for selected in (default, self.home):
            env = dict(os.environ, SOLVEALOUD_HOME="" if selected == default else str(selected))
            raw = subprocess.check_output([sys.executable, "-c", script, str(self.home)], cwd=ROOT, env=env)
            self.assertEqual(list(map(Path, json.loads(raw))),
                             [selected / "math-report.json", selected / "stem/report.json",
                              selected / "stem/approval.json", default / "stem"])


if __name__ == "__main__":
    unittest.main()
