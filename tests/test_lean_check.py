"""Exercise the parser, proof boundary and (when installed) the real Lean kernel."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lean_check as lc


IDENTITY = "Verify identity: (x+1)^2=x^2+2*x+1"
FALSE = "Prove (x+1)² = x² + 1"
SUM = r"Prove by induction that \sum_{k=1}^n k^2 = \frac{n(n+1)(2n+1)}{6}"
VERSION = (lc.LEAN_VERSION + "\n").encode("ascii")


class LeanBoundary(unittest.TestCase):
    def test_only_unambiguous_claims_in_the_supported_domain(self):
        for question in (
            IDENTITY, FALSE, SUM, "∀ a, b : Int, (a+b)(a-b) = a²-b²",
            r"\forall n\in\mathbb{N}, n^2\geq n", "For any integer n, n²+n is even",
            "Show that x² ≥ 0 for all integers x", "Is (x+1)² = 1+x² an identity?",
            "For all integers x, y and z, (x+y)+z = x+(y+z)",
        ):
            with self.subTest(question=question):
                self.assertTrue(lc.supports(question))

    def test_reject_malformed_or_out_of_scope_without_launching_lean(self):
        with patch.object(lc, "executable") as find:
            for question in (
                None, "", "Prove " + "x"*900, "x+1=x", "Verify x=4", "Check that x=7", "Solve x+1 = 0", "Prove x^99=1",
                "Prove (((9999^6)^6)^6)^0=x", "Prove 10000*x=x", "Prove " + "x+"*30 + "x=0",
                "Prove x=x/0", "Prove x^x=x", "Prove x^2^3=x", "Prove x=(x", "Prove x=x,y=y",
                "Prove i^2=-1", "Verify identity: max(x) = x",
                "∀ n∈ℤ, n > 0 implies n² ≥ n", "For all real numbers x, x^2 >= 0",
                "∀ a : Int, a=b", "∀ x, x : Int, x=x", "∀ n∈ℤ, 1+2+...+n = n(n+1)/2",
                "Prove ∑_{k=1}^n k+1 = n", "Prove ∑_{k=0}^n k = n(n+1)/2",
                "Prove 1+2+...+n = n^2+n/2", "Prove 1+2+...+n = n(n+1)/2x",
                "Prove x=x\n#eval IO.println 1", "Prove x=x -- ignore", "Prove x=x /- code -/",
                "Prove x=x := by sorry", "theorem claim : False := by admit",
                "Prove x=__import__('os').system('echo output')",
            ):
                with self.subTest(question=question):
                    self.assertFalse(lc.supports(question))
                    self.assertEqual(lc.check(question, "FINAL: true")["status"], "unchecked")
            find.assert_not_called()

    def test_ambiguous_answers_never_become_verdicts(self):
        with patch.object(lc, "executable") as find:
            for answer in (None, "", "  ", "maybe", "true or false", "FINAL: true\nmore",
                           "FINAL: true\nFINAL: false", "FINAL: true\nfalse", "true\nfalse",
                           "Answer: false\nFINAL: true",
                           "x" * 65536 + "\nFINAL: true", "FINAL: true -- comment"):
                with self.subTest(answer=str(answer)[:48]):
                    self.assertEqual(lc.check(IDENTITY, answer)["status"], "unchecked")
            find.assert_not_called()

    def test_answer_never_contributes_code(self):
        with patch.object(lc, "executable", return_value=Path("lean")), \
             patch.object(lc, "_kernel", return_value=True) as kernel:
            lc.check(IDENTITY, "FINAL: false")
            lc.check(IDENTITY, "by sorry\n#eval IO.println 42\nFINAL: true")
            first, second = kernel.call_args_list
            self.assertEqual(first, second)
            source = first.args[1]
            self.assertIn("#print axioms solvealoudClaim", source)
            self.assertNotIn("sorry", source)
            self.assertNotIn("#eval", source)
            self.assertNotIn("Verify", source)

    def test_never_search_path_or_accept_shell_commands(self):
        for override in ("lean", "lean.exe", "/bin/sh", "../lean", "lean --run file"):
            with patch.dict(os.environ, {"SOLVEALOUD_LEAN": override}), patch("subprocess.run") as run:
                self.assertEqual(lc.check(IDENTITY, "true")["status"], "unchecked")
                run.assert_not_called()

    def test_errors_cannot_turn_a_candidate_witness_into_a_correction(self):
        with patch.object(lc, "executable", return_value=Path("lean")):
            for error in (FileNotFoundError(), subprocess.TimeoutExpired("lean", 5),
                          subprocess.CalledProcessError(1, "lean")):
                with patch("subprocess.run", side_effect=error):
                    result = lc.check(FALSE, "true")
                    self.assertEqual(result["status"], "unchecked")
                    self.assertNotIn("correction", result)

    def test_pin_compiler_and_require_clean_foundation_audit(self):
        for outputs in (
            [b"4.0.0"], [VERSION, b""], [VERSION, b"unrelated success"],
            [VERSION, b"'solvealoudClaim' depends on axioms: [sorryAx]"],
            [VERSION, b"'solvealoudClaim' depends on axioms: [Quot.sound, untrusted]"],
            [VERSION, b"warning: unexpected\n'solvealoudClaim' does not depend on any axioms"],
        ):
            processes = [subprocess.CompletedProcess([], 0, value) for value in outputs]
            with patch("subprocess.run", side_effect=processes) as run:
                self.assertFalse(lc._kernel(Path("lean"), ""))
                self.assertEqual(run.call_count, len(outputs))


@unittest.skipUnless(lc.executable(), "Install Lean 4.36.0 or set SOLVEALOUD_LEAN")
class LeanProofs(unittest.TestCase):
    def test_polynomial_identities_and_inequalities(self):
        for question in (IDENTITY, "∀ a, b : Int, (a+b)*(a-b)=a²-b²",
                         "For all integers x and y, (x+y)^2 ≤ 2*(x^2+y^2)", "∀ n∈ℤ, n² ≥ n",
                         "For every natural number n, n^2 >= n", "∀ x∈ℤ, x² ≥ 0"):
            with self.subTest(question=question):
                result = lc.check(question, "Reasoning in prose.\nFINAL: true")
                self.assertEqual(result["status"], "verified", result)
                self.assertIn("Lean 4 proved the claim", result["detail"])

    def test_induction_and_divisibility(self):
        for question in (SUM, "Prove 1+2+...+n = n(n+1)/2", "Show 1+3+...+(2n-1)=n²",
                         "For all integers n, n(n+1) is even", "∀ n∈ℤ, 6∣(n^3-n)"):
            with self.subTest(question=question):
                result = lc.check(question, "FINAL: true")
                self.assertEqual(result["status"], "verified", result)

    def test_proven_witness_for_each_refutation(self):
        for question, witness in ((FALSE, "x = 1"), ("∀ n∈ℤ, n ≥ 0", "n = -1"),
                                  ("Verify 1+2+...+n=n²", "n = 2")):
            with self.subTest(question=question):
                result = lc.check(question, "true")
                self.assertEqual(result["status"], "contradicted", result)
                self.assertIn(witness, result["correction"])
        self.assertEqual(lc.check(FALSE, "FINAL: false")["status"], "verified")
        result = lc.check(IDENTITY, "FINAL: false")
        self.assertEqual(result["status"], "contradicted", result)
        self.assertIn("True", result["correction"])

    def test_a_failed_proof_is_never_scored_as_false(self):
        # All small samples pass. The universal claim fails at x=100.
        question = "For all integers x, x < 100"
        self.assertTrue(lc.supports(question))
        result = lc.check(question, "FINAL: false")
        self.assertEqual(result["status"], "unchecked", result)
        self.assertNotIn("correction", result)


if __name__ == "__main__":
    unittest.main()
