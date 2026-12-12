"""Check the published training data without a model, network or numerical packages."""
import cmath
import contextlib
import hashlib
import io
import json
import math
import re
import sys
import tempfile
import unicodedata
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stem import curriculum, verified_examples

HERE = curriculum.HERE


def template(row):
    # Ignore punctuation, spacing and numeric substitutions, including superscripts.
    text = unicodedata.normalize("NFKC", row["question"]).casefold()
    return re.sub(r"[\d\W_]+", " ", text).strip()


class VerifiedExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = verified_examples.examples()

    def pairs(self, family):
        for row in self.rows:
            if verified_examples.family(row) == family:
                yield row["question"], row["answer"]

    def test_exact_rebuild_and_preserved_splits(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(curriculum, "HERE", Path(tmp)):
            with contextlib.redirect_stdout(io.StringIO()):
                curriculum.main()
            for name in ("train.jsonl", "heldout.jsonl"):
                self.assertEqual((Path(tmp) / name).read_bytes(), (HERE / name).read_bytes())

        lines = (HERE / "train.jsonl").read_bytes().splitlines(keepends=True)
        self.assertEqual(hashlib.sha256(b"".join(lines[:385])).hexdigest(),
                         "b09a34d922931e0b47fad54de9e95f8aaa95aae475f76f90d230bb2c040de211")
        self.assertEqual(hashlib.sha256((HERE / "heldout.jsonl").read_bytes()).hexdigest(),
                         "b97afeeaf70f7b94c37ffd4707abe887fccc8ce6d0e076a4c9d7f10fed55af72")
        self.assertEqual(list(map(json.loads, lines[385:])), self.rows)

    def test_no_reused_question_templates(self):
        train = [json.loads(s) for s in (HERE / "train.jsonl").read_bytes().splitlines()]
        heldout = [json.loads(s) for s in (HERE / "heldout.jsonl").read_bytes().splitlines()]
        heldout.extend(json.loads((HERE / "math_levels.json").read_bytes()))
        self.assertFalse(set(map(template, train)) & set(map(template, heldout)))
        self.assertFalse(set(map(template, train[:385])) & set(map(template, self.rows)))

    def test_balanced_rounds_and_fresh_records(self):
        self.assertEqual(len(set(verified_examples.FAMILIES)), 12)
        names = tuple(map(verified_examples.family, self.rows))
        self.assertEqual(names, verified_examples.FAMILIES * 6)
        self.assertEqual(len({r["question"] for r in self.rows}), 72)
        copy = verified_examples.examples()
        copy[0]["question"] = "An unknown problem"
        with self.assertRaises(KeyError):
            verified_examples.family(copy[0])
        self.assertEqual(self.rows, verified_examples.examples())

    def test_numerical_stability(self):
        for question, answer in self.pairs("tied_softmax"):
            count, high, tail, low = map(int, re.findall(r"-?\d+", question))
            probability = float(re.search(r"≈ ([0-9]+\.[0-9]+)", answer)[1])
            self.assertAlmostEqual(probability * (count + tail * math.exp(low - high)), 1, places=7)
        for question, answer in self.pairs("stable_roots"):
            b, c = map(int, re.findall(r"[bc]=(\d+)", question))
            root = int(re.search(r"giving x=(\d+)", answer)[1])
            self.assertEqual(root**2 - b*root + c, 0)
            self.assertLess(2*root, b)

    def test_prime_subgroup_labels(self):
        labels = []
        for question, answer in self.pairs("subgroup_order"):
            n, p, q = map(int, re.findall(r"\d+", question))
            orders = [n // math.gcd(n, k) for k in (p, q)]
            labels.append(re.search(r"so ([PQ]) has prime order", answer)[1])
            for label, order in zip("PQ", orders):
                prime = order > 1 and all(order % j for j in range(2, math.isqrt(order) + 1))
                self.assertEqual(label == labels[-1], prime)
                self.assertIn(f"|{label}|={order}", answer)
        self.assertCountEqual(labels, "PPPQQQ")

    def test_contour_integrals_by_quadrature(self):
        boundaries = set()
        for question, answer in self.pairs("residues"):
            a, b, radius = map(int, re.findall(r"[−=](\d+)", question))
            if radius in (a, b):
                self.assertIn("undefined", answer)
                boundaries.add(radius == a)
                continue
            samples = (cmath.rect(radius, math.tau*k/512) for k in range(512))
            integral = sum(z / ((z-a)*(z-b)) for z in samples) / 512
            match = re.search(r"normalized integral is ([-0-9/]+)", answer)
            target = Fraction(match[1]) if match else 0
            if not match:
                self.assertIn("zero", answer)
            self.assertLess(abs(integral - target), 1e-10)
        self.assertEqual(boundaries, {False, True})

    def test_spectrum_by_direct_dft(self):
        for question, answer in self.pairs("spectrum"):
            n, dc, amplitude = map(int, re.findall(r"\d+", question)[:3])
            constant, alternating, nyquist, energy = map(int, re.findall(
                r"(?:contributes? |Nyquist bin | = )(\d+)", answer))
            data = [dc + amplitude*(-1)**k for k in range(n)]
            self.assertEqual(sum(x*x for x in data), energy)
            for k in range(n):
                value = sum(x * cmath.exp(-1j*math.tau*j*k/n) for j, x in enumerate(data))
                self.assertLess(abs(value - {0: constant, nyquist: alternating}.get(k, 0)), 1e-10)


if __name__ == "__main__":
    unittest.main()
