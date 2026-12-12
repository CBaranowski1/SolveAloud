"""Regress topic routing separately from any model's numerical accuracy."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from math_reference import select_references


class ReferenceTests(unittest.TestCase):
    def test_original_screen_topic_coverage(self):
        rows = json.loads((ROOT / 'stem/math_levels.json').read_text(encoding='utf-8'))
        for row in rows:
            with self.subTest(question=row['question']):
                hits = select_references(row['question'])
                self.assertTrue(hits)
                self.assertEqual(hits[0]['topic'].split(' / ')[0], row['topic'])

    def test_specific_topics_and_notation(self):
        examples = [
            ("Find f'(1)", 'differentiation'), ("Find f'''(0)", 'differentiation'),
            ('y′ − 4y = 2', 'first order'), ("y' - 3y=0", 'first order'),
            ("y'' - 4y' + 3y = 0", 'second order'), ('x² − 4x + 3 = 0', 'quadratics'),
            (r'\frac{dy}{dx}', 'differentiation'), (r'\nabla \cdot F', 'flux'),
            (r'\iint_D f(x,y) dx dy', 'multiple integrals'),
            (r'\int_0^1\int_0^x y dy dx', 'multiple integrals'),
            ('∭ xyz dV', 'multiple integrals'), ('∂f/∂x', 'gradient'),
            ('Which critical points are saddles?', 'gradient'),
            ('Find the directional derivative', 'gradient'),
            ('Find the improper integral of f(t)', 'integration techniques'),
            (r'\sum_{n=0}^\infty x^n', 'series'), (r'P(A \mid B)', 'Bayes'),
            (r'\sin^{2} x', 'Trigonometry'), ('Use proof by induction', 'induction'),
            ('Explain graph theory', 'graphs'), ('Find the determinant', 'determinants'),
            ('Check uniform convergence', 'convergence'), ('Classify subgroups', 'groups')]
        for question, topic in examples:
            with self.subTest(question=question):
                refs = select_references(question)
                self.assertTrue(refs)
                self.assertIn(topic, refs[0]['topic'])

    def test_question_overrides_page(self):
        page = 'Use the ratio test for a power series. ' * 50
        self.assertEqual(len(select_references('Explain Bayes theorem', page)), 1)
        self.assertIn('Bayes', select_references('Explain Bayes theorem', page)[0]['topic'])
        self.assertIn('series', select_references('Explain this page', page)[0]['topic'])

    def test_new_scans_and_unambiguous_notation(self):
        for question, expected in [
            ('Solve 2x²−7x+3=0', 'quadratics'),
            ('5x² + 3x – 13 = 0', 'quadratics'),
            ('Solve t²=9', 'quadratics'),
            ('Solve 2x+3=5', 'linear equations'),
            ('Compute det(A) for A=[[2,1],[1,3]].', 'determinants'),
            ('Integrate exp(-x) from zero to infinity.', 'integration techniques'),
            (r'\int_{0}^{\infty} x e^{-x} dx', 'integration techniques'),
            ('Find the area bounded by y=x², y=1', 'area between curves'),
            ('What is sin(π/4)?', 'Trigonometry'),
            ('What is the hypotenuse of a right triangle?', 'right triangles'),
            ('Evaluate 6!', 'counting'),
            ('Use Euler’s formula to find (1+i)^8.', 'polar form'),
            ('Show every finite integral domain is a field.', 'integral domains'),
            ('Prove every compact subset of R is bounded.', 'continuity'),
            ('Does the sequence converge uniformly?', 'convergence'),
        ]:
            with self.subTest(question=question):
                self.assertIn(expected, select_references(question)[0]['topic'])

    def test_similar_topics_use_distinct_formulas(self):
        for question, expected, excluded in [
            ('Find the surface integral of the scalar function f(x,y,z)=1 over the unit sphere.',
             'scalar surface integrals', 'flux'),
            (r'\iint_S x^2 dS', 'scalar surface integrals', 'flux'),
            ('Find the outward flux through a sphere.', 'flux', 'scalar surface integrals'),
            ('Evaluate ∑_{k=1}^{10} k', 'finite sums', 'series'),
            (r'\sum_{k=1}^{\infty} 1/k^2', 'series', 'finite sums'),
            ("Solve the second-order differential equation y''+3y'+2y=0", 'second order', 'first order'),
            ('On x^2 + xy + y^2 = 7, find dy/dx.', 'differentiation', 'quadratics'),
        ]:
            with self.subTest(question=question):
                topics = [card['topic'] for card in select_references(question)]
                self.assertIn(expected, topics[0])
                self.assertNotIn(excluded, ' '.join(topics))

    def test_higher_stem_tools(self):
        examples = [
            ('Use Lagrange multipliers for constrained extrema', 'Lagrange', '∇g≠0'),
            ('Find the tangent plane to the level surface', 'tangent planes', '∇F(p)≠0'),
            ('Calculate the cross product', 'vector products', 'ℝ³'),
            ('Solve Ax = b by Gaussian elimination', 'linear systems', 'rank([A|b])'),
            ('Find a least-squares solution to Ax=b', 'least squares', 'Full column rank'),
            ('Explain the Moore–Penrose pseudoinverse by SVD', 'singular value', 'orthogonal'),
            ('Which Fourier series represents this function?', 'Fourier series', 'one-sided limits'),
            ("Laplace transform of y'' with initial conditions", 'Laplace', 'exponential order'),
            ('Apply the residue theorem at the simple poles', 'residues', 'no poles on C'),
            ('Compute standard error of the sample mean', 'standard errors', 'independent'),
            ('What are standard errors?', 'standard errors', 'finite variance'),
            ('Newton–Raphson iteration', 'root finding', 'simple root'),
            ('Use Simpson’s rule to approximate this definite integral', 'quadrature', 'even n')]
        for question, topic, condition in examples:
            with self.subTest(question=question):
                card = select_references(question)[0]
                self.assertIn(topic, card['topic'])
                self.assertIn(condition, card['formulas'])
                self.assertLess(len(card['formulas']), 400)

    def test_precise_stem_terms_only(self):
        for question in ('Find the residue left on the plate', 'The plane took off near the pole',
                         'What did Newton discover about light?', 'How do I redirect standard error to a file?',
                         'Explain the product launch', 'Describe seasonal transformations',
                         'Check the multiplier on the purchase order', 'How is confidence measured?',
                         'Explain the cost of a normal flight', 'What is the average width of the panels?'):
            self.assertEqual(select_references(question), [], question)

    def test_no_unrelated_matches(self):
        for q in ('What is a group of people?', 'Find average sales per row', 'Sort the table by rank',
                  'Read the conversion rate and total units', 'Debug this Python code for a derivative',
                  'How do I order a ring?', 'What is the second season of this TV series?',
                  'What is the database limit?', 'What is a vector image?', 'Integrate our API'):
            self.assertEqual(select_references(q), [], q)
        for page in ('Columns ["derivative","eigenvalue"]\nRow 1 ["Bayes","quadratic"]',
                     '```python\nprint("Bayes")\n```'):
            self.assertEqual(select_references('Explain this', page), [])

    def test_static_bounded_results(self):
        q = "eigenvectors, Bayes, trigonometry, Jordan blocks, Taylor series, SECRET_SENTINEL"
        refs = select_references(q)
        self.assertEqual(len(refs), 3)
        self.assertLess(len(json.dumps(refs, ensure_ascii=False)), 1700)
        self.assertNotIn('SECRET_SENTINEL', str(refs))
        for item in refs:
            self.assertEqual(set(item), {'topic', 'formulas', 'level'})
            self.assertIn(item['level'], (1,2,3))
        refs[0]['topic'] = 'mutated'
        self.assertNotEqual(select_references(q)[0]['topic'], 'mutated')


if __name__ == '__main__':
    unittest.main()
