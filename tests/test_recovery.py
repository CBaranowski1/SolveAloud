"""Run incomplete model streams through the real paired tutor and desktop decoder."""
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
from importlib.util import find_spec
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import answer_review
import dashboard_server
import dashboard_store
import harness
import tutor_plan
from test_answer_review import Engine, wire
from test_table_rate import ASK, HEADERS, table


PROBLEM = 'Find the directional derivative of f(x,y)=xy at (2,1) toward (5,5).'
AGREE = wire('{"status":"agree","detail":"The direction is a unit vector."}')


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        folder = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, {'SOLVEALOUD_HOME': folder}))
        cls.engine = stack.enter_context(ThreadingHTTPServer((harness.HOST, 0), Engine))
        Thread(target=cls.engine.serve_forever, args=(0.05,), daemon=True).start()
        stack.callback(cls.engine.shutdown)
        key, cls.secret = secrets.token_hex(24), secrets.token_hex(24)
        cls.engine.expected = 'Bearer ' + key
        cls.bridge = harness.start_bridge('123456789012', 0, cls.engine.server_port,
                                          engine_key=key, desktop_key=cls.secret)
        stack.callback(cls.bridge.shutdown)

    def setUp(self):
        self.book = dashboard_store.create({'title': 'Motion', 'source': 'table',
                                            'pages': [table(HEADERS, [['Cart', '36', '9']])]})
        self.addCleanup(dashboard_store.delete, self.book['id'])

    def ask(self, problem, *replies):
        self.engine.calls = []
        self.engine.replies = list(replies)
        body = {'question': problem, 'task': 'ask', 'id': self.book['id'],
                'revision': self.book['revision']}
        result = dashboard_server.ask(self.bridge.server_port, self.secret, body)
        self.assertNotIn('hidden', result['text'])
        self.assertNotIn('discarded', result['text'])
        return result

    def test_replacement_gets_full_review_and_only_one_record(self):
        response = self.ask(PROBLEM, wire('discarded', finish='length'),
                            wire('<think>hidden</think>The result is 11/5.'), AGREE)
        self.assertFalse(response['partial'])
        self.assertIn('second pass agreed', response['text'])
        self.assertEqual(response['text'].count('11/5'), 1)
        first, second, audit = self.engine.calls
        self.assertEqual((first['max_tokens'], second['max_tokens']), (4096, 6144))
        self.assertEqual(first['messages'][1], second['messages'][1])
        self.assertIn('∇f', second['messages'][0]['content'])
        self.assertFalse(second['chat_template_kwargs']['enable_thinking'])
        self.assertNotIn('discarded', json.dumps([second, audit]))
        self.assertEqual(audit['messages'][0]['content'], answer_review.REVIEW_PROMPT)
        self.assertEqual(json.loads(audit['messages'][1]['content'])['draft'], 'The result is 11/5.')
        events = dashboard_store.overview()['events']
        self.assertEqual([(e['task'], e['check']) for e in events], [('ask', 'agreed')])

    def test_bad_retry_does_not_release_rejected_answer(self):
        response = self.ask(PROBLEM, wire(''), wire('discarded'),
                            wire('{"status":"issue","detail":"Check the direction."}'))
        self.assertIn('withheld', response['text'])
        self.assertEqual(dashboard_store.overview()['events'][0]['check'], 'flagged')

    def test_empty_hidden_malformed_and_interrupted_streams(self):
        for failed in (wire(' '), wire('<think>hidden'), wire('FINAL:'),
                       wire('discarded')[:-12], b'data: not JSON\n\n'):
            with self.subTest(kind=failed[-25:]):
                out = self.ask('Prove uniform convergence by bounding the supremum.',
                               failed, wire('A compact proof.'), AGREE)
                self.assertIn('A compact proof.', out['text'])
                self.assertFalse(out['partial'])
                first, retry, audit = self.engine.calls
                self.assertTrue(first['chat_template_kwargs']['enable_thinking'])
                self.assertFalse(retry['chat_template_kwargs']['enable_thinking'])
                self.assertLessEqual(retry['max_tokens'], max(tutor_plan.BUDGETS))
                for request in (retry, audit):
                    self.assertNotIn('hidden', request['messages'][1]['content'])

    def test_two_failures_preserve_one_safe_fragment_or_explicit_failure(self):
        partial = wire('Safe fragment.', finish='length')
        for first, second in ((partial, wire('discarded', finish='length')),
                              (wire('<think>hidden'), partial), (partial, wire('')),
                              (wire('<think>hidden'), wire('')), (wire('FINAL:'), partial),
                              (wire(''), wire('')), (wire('FINAL:'), wire(r'$\boxed{}$'))):
            with self.subTest(first=first[-60:], second=second[-60:]):
                response = self.ask(PROBLEM, first, second, wire('discarded'))
                self.assertTrue(response['partial'])
                self.assertIn('Continue answer', response['text'])
                self.assertNotIn('FINAL:', response['text'])
                self.assertNotIn('boxed', response['text'])
                self.assertEqual(response['text'].count('Safe fragment.'), int(partial in (first, second)))
                self.assertEqual(len(self.engine.calls), 2)
                self.assertEqual(dashboard_store.overview()['eventCount'], 0)

    def test_warning_or_review_cannot_overflow_the_reader(self):
        # Near the UTF-16 limit with a mix of one- and two-unit characters.
        text = 'x' * 32000 + '🚲' * 6500
        for replies in ((wire(text, finish='length'), wire('')), (wire(text), AGREE)):
            with self.subTest(length_stop=b'length' in replies[0]):
                response = self.ask(PROBLEM, *replies)
                self.assertTrue(response['partial'])
                self.assertTrue(response['text'].startswith('Incomplete and unverified.'))
                self.assertIn('🚲', response['text'])
                self.assertLessEqual(len(response['text'].encode('utf-16-le')), answer_review.MAX_VISIBLE_BYTES)
                self.assertEqual(dashboard_store.overview()['eventCount'], 0)

    def test_no_retry_uses_a_shorter_version_of_the_problem(self):
        def clipped(messages, requested, *args, **kwargs):
            if requested > 4096:
                return [messages[0], dict(messages[1], content='missing conditions')], requested
            return messages, requested
        with patch.object(harness.context_budget, 'fit', side_effect=clipped):
            self.ask(PROBLEM, wire(''), wire('A solution.'), AGREE)
        first, retry, _ = self.engine.calls
        self.assertEqual(first['messages'], retry['messages'])
        self.assertEqual(first['max_tokens'], retry['max_tokens'])

    def test_supported_table_survives_a_missing_or_broken_model(self):
        for replies in [[], [wire('discarded', finish='length')], [wire('')]]:
            with self.subTest(replies=len(replies)):
                response = self.ask(ASK, *replies)
                self.assertIn('4 m/s', response['text'])
                self.assertFalse(response['partial'])
                self.assertEqual(len(self.engine.calls), 1)
                self.assertEqual(dashboard_store.overview()['events'][0]['check'], 'exact')

    @unittest.skipUnless(find_spec('sympy'), 'Optional SymPy runtime')
    def test_partial_is_never_verified_only_the_question_is_computed(self):
        result = self.ask('Differentiate x^3', wire('discarded\nFINAL: 2*x', finish='length'))
        self.assertIn('SymPy calculation.', result['text'])
        self.assertIn('3*x^2', result['text'])
        self.assertEqual(len(self.engine.calls), 1)
        self.assertEqual(dashboard_store.overview()['events'][0]['check'], 'exact')

    def test_recovery_covers_numerical_questions_and_code_not_simple_reading(self):
        for q in ('How many outcomes are possible?', 'What is the pressure in pascals?',
                  'Explain photosynthesis.', 'Why divide distance by time?',
                  'Explain the complexity of this Python algorithm.', 'What is 25 percent of 40?'):
            with self.subTest(question=q):
                result = self.ask(q, wire(''), wire('Recovered answer.'), AGREE)
                self.assertIn('Recovered answer.', result['text'])
                self.assertEqual(len(self.engine.calls), 3)
        for q in ('Describe the main character.', 'What happened in 1776?',
                  'What does the poet mean in stanza 2?'):
            with self.subTest(question=q):
                plain = self.ask(q, wire('A traveler.'))
                self.assertEqual(plain['text'], 'A traveler.')
                self.assertEqual(len(self.engine.calls), 1)

    def test_screening_questions_use_the_guarded_route(self):
        bank = Path(__file__).resolve().parents[1] / 'stem'
        math = json.loads((bank / 'math_levels.json').read_text(encoding='utf-8'))
        stem = [json.loads(line) for line in (bank / 'heldout.jsonl').read_text(encoding='utf-8').splitlines()]
        for i, row in enumerate(math + stem):
            with self.subTest(index=i):
                payload = {'messages': [{'content': row['question']}]}
                self.assertIsNotNone(harness._prepare_turn(payload)[2])


if __name__ == '__main__':
    unittest.main()
