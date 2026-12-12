"""Exercise final-result checks, ambiguity handling and worker boundaries."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sympy_check as checker

try:
    import sympy
except ImportError:
    sympy = None


@unittest.skipUnless(sympy, "Install the optional SymPy math runtime")
class Results(unittest.TestCase):
    def verdict(self, question, answer):
        self.assertTrue(checker.supports(question), question)
        return checker._verify(sympy, *checker._inputs(question, answer))

    def test_independent_worker_and_final_line(self):
        for question, answer in [
            ('Differentiate x^3 + 2x', 'Use the power rule.\nFINAL: 3x^2 + 2'),
            ('Integrate 2x dx', 'An antiderivative follows.\n\\[\n\\boxed{x^2 + C}\n\\]'),
            ('Solve x^2 - 2 = 0', r'\boxed{x = \pm\sqrt{2}}'),
        ]:
            with self.subTest(question=question):
                r = checker.check(question, answer)
                self.assertEqual(r["status"], "verified", r)
                self.assertNotIn("correction", r)

    def test_exact_expressions(self):
        for question,answer in [
            ("Compute 1/3 + 1/6", "1/2"),
            ("Evaluate -2^2 + 5", "1"),
            ("What is 0.1+0.2?", "0.3"),
            ("Expand (x + 2)^3", "x^3+6x²+12x+8"),
            ("Simplify 2(x+3)-x", "**Final:** $x+6$"),
            ("Verify the identity (x+1)^2=x^2+2x+1", "yes"),
            ("Verify that (x+1)^2=x^2+2x+1 for all real x", "true"),
            ("Is x²+x=3x true for all real x?", "false"),
            ("Is 2+3=5?", "true"),
            ("Solve for x: 3x−6 = 12", "x = 6"),
            ("Solve 2x²−7x+3=0", r'\boxed{x=3\text{ or }x=\frac{1}{2}}'),
            ("Solve x^2=9 over the reals", r'x\in\{-3,3\}'),
            ("Find the roots of (x+3)^2", "x=-3"),
            ("Solve x^2 + x - 1=0", r'\boxed{x=\frac{-1\pm \sqrt{5}}{2}}'),
            ("Find the real roots of x²+1", "No real roots."),
        ]:
            with self.subTest(question=question):
                self.assertEqual(self.verdict(question,answer)["status"],"verified")

    def test_calculus_and_notation(self):
        for question,answer in [
            ("Differentiate f(x)=3x^2+2x-5", "f′(x)=6x+2"),
            ("Find the derivative of $f(x)=x^4$ with respect to x.", "4x^3"),
            ("Find the derivative of x^4 at x = -2", "-32"),
            ("Differentiate sin(2x) at 0", "2"),
            ("Find f'(x) if f(x)=3x^2", "6x"),
            (r"Compute $\frac{d}{dx}(\sin(3x))$", r'$3\cos(3x)$'),
            (r"Differentiate x\sin(x)", r"\sin(x)+x\cos(x)"),
            ("d/dx sin(x^2)", "2x cos(x^2)"),
            ("Find the second derivative of x^4+sin(x)", "f''(x)=12x²-sin(x)"),
            ("Integrate x^3 dx", "x^4/4 + C"),
            ("Integrate cos(x) dx", "sin(x)+C"),
            ("Integrate x² dx", "x^3/3 + 2"),
            ("Find the integral from 0 to 1 of x^2 dx", r'\frac{1}{3}'),
            ("Find the integral of x^2 from 0 to 1.", "1/3"),
            ("Integrate x from 0 to 1 dx", "1/2"),
            (r"\int_{-2}^{3} x^{3} \,dx", r'\boxed{\frac{65}{4}}'),
            (r"Evaluate \int_{0}^{1}2x\,dx", "1"),
            ("Evaluate ∫₀¹ x² dx", "1/3"),
            ("Integrate 2x+3 from 1 to -2", "-6"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(self.verdict(question,answer)["status"],"verified")

    def test_mismatch_gives_specific_independent_result(self):
        for q,a,expected in [
            ('Solve x^2 = 4','x = 2','-2'),
            ('Solve x^2 = 4','x = -2 or x = 3','{-2, 2}'),
            ('Solve x^2 = -4','x = 2','no real solutions'),
            ('Solve 3x−6 = 12','x=-6','{6}'),
            ('Integrate x^2 dx','2x','x^3/3'),
            ('Integrate x^2 from 0 to 1','0.33','1/3'),
            ('Differentiate x^2','2','2*x'),
            ('Differentiate sin(x)','sin(x)','cos(x)'),
            ('Verify identity: 3x=4x','yes','not identically zero'),
            ('Simplify (x+1)^2','x^2 + 1','2*x'),
        ]:
            with self.subTest(question=q):
                result = self.verdict(q,a)
                self.assertEqual(result['status'],'contradicted')
                self.assertIn(expected,result['correction'])

    def test_unsupported_is_not_a_failed_proof(self):
        for q,a in [('Solve x^3=3','3'),('Calculate 1/0','0'),
                    ('Verify identity: sin(x)^2+cos(x)^2=1','yes')]:
            self.assertEqual(checker.check(q,a)['status'],'unchecked')


class Boundaries(unittest.TestCase):
    def test_unsupported_inputs_never_launch(self):
        with patch.object(checker.subprocess,'run') as worker:
            for q,a in [
                ('Differentiate x^2','I think the value is 2x. Then x.'),
                ('Differentiate x^2','FINAL: 2x\nFINAL: 8x'),
                ('Differentiate x^2',r'\boxed{2x}\n\boxed{5x}'),
                ('Differentiate x^2','FINAL: 2x\nThis was actually wrong.'),
                ('Differentiate x^2','FINAL: 2\nx'),
                ('Differentiatex^2','2x'),
                (r'Compute \frac{d}{dx}(x^2)+1','2x'),
                ('d/dx (x^2)*x','3x^2'),
                ('d/dx sin(x)+x','cos(x)+1'),
                ('d/dx y=x^2','2x'),
                ('Solve x(x-1)=0','x=1,000'),
                ('2+2','\\boxed{9}\nFINAL: 4'),
                ('Differentiate x^2','2x' * 20000),
                ('Differentiate x^2','2x' + ' ' * 20000 + ' for x > 0'),
                ('Solve x^2=1','x=1, x=-1, x=3'),
                ('Solve x²=1 for positive x','1'),
                ('Expand (x+1)^12345678','0'),
                ('Simplify ((x+1)^8)^8','1'),
                ('Integrate 1/x from -1 to 1','0'),
                ('Integrate x dx dx','x^2/2+C'),
                ('∫_0^12x dx','1'),
                ('What is 1/3?', 'FINAL: 0.333...'),
                ('What is 1/3?', 'FINAL: 1/3?'),
                ('What is 1/3?', 'FINAL: 0.3(3)'),
                ('Simplify x/x','1'), ('Simplify x^2 + 1/2x','x'),
                ('Compute 2^3^3','0'), ('Calculate 10^0','1'),
                ('Calculate ' + '9'*200, '1'),
                ('Calculate ' + '('*60 + '1' + ')'*60, '1'),
                ('Calculate ' + '2+'*200 + '2', '1'),
                ('Differentiate 0.1*x','x/10 + 1/0'),
                ('Prove that every finite group of order 45 is abelian','yes'),
                ('Solve the equation on page 4','x=2'),
                ('x^2', '2x'),('Find the integral of t^2 dt', 'x^3/3'),
                ("Calculate __import__('os')","0"),
                ("Simplify x.__class__","x"),
                ("Differentiate x^3","3x^2; print('no')"),
                ("Differentiate x^2", "2x + __import__('os')"),
                ('Simplify x^2', '2x' + '\u200b'),
                (None, '0'), ('2+4',None), ('','')
            ]:
                with self.subTest(q=q):
                    self.assertEqual(checker.check(q,a)['status'],'unchecked')
            worker.assert_not_called()

    def test_timeout_or_invalid_worker_cannot_certify_answer(self):
        with patch.object(checker.subprocess,'run') as worker:
            worker.side_effect = subprocess.TimeoutExpired(['python'],1)
            self.assertEqual(checker.check('Differentiate x^2','2x')['status'],'unchecked')
            call = worker.call_args
            self.assertNotIn('Differentiate x^2', str(call.args[0]))
            self.assertIn('-I',call.args[0])
            self.assertFalse(call.kwargs.get('shell',False))
            self.assertLessEqual(call.kwargs['timeout'],10)
            worker.side_effect = None
            worker.return_value.stdout = b'{"status":"verified"}'
            self.assertEqual(checker.check('Differentiate x^2','2x')['status'],'unchecked')


if __name__ == '__main__':
    unittest.main()
