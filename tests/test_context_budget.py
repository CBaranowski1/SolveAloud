"""Local context limits and authenticated, bounded token counting."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import context_budget as budget


HINT = 'Teaching preference: Define unfamiliar terms.\nStudent request:\n'


def pair(user):
    return [{'role': 'system', 'content': 'Teach carefully.'},
            {'role': 'user', 'content': user}]


def units(text):
    return (len(text.encode()) + 2) // 3


class Tokenizer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.calls.append((self.path, self.headers['Authorization'],
                                  body['add_special'], body['parse_special']))
        self.send_response(self.server.status)
        self.send_header('Location', '/forbidden')
        self.end_headers()
        payload = self.server.raw or json.dumps({'tokens': [9] * units(body['content'])}).encode()
        self.wfile.write(payload)


class Context(unittest.TestCase):
    def server(self, status=200, raw=None):
        srv = HTTPServer(('127.0.0.1', 0), Tokenizer)
        srv.status, srv.raw, srv.calls = status, raw, []
        thread = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(srv.shutdown)
        return srv

    def test_short_prompt_skips_tokenizer(self):
        source = pair('What is acceleration?')
        with patch.object(budget.http.client, 'HTTPConnection') as api:
            self.assertEqual(budget.fit(source, 8192, 1, 'test'), (source, 8192))
            api.assert_not_called()

    def test_tokenizer_preserves_context_when_it_fits(self):
        srv = self.server()
        source = pair('mixed prose ' * 1100)
        self.assertEqual(budget.fit(source, 8192, srv.server_port, 'test'), (source, 8192))
        self.assertEqual(srv.calls, [('/tokenize', 'Bearer test', False, False)] * 2)

    def test_long_question_keeps_teaching_style_and_both_ends(self):
        srv = self.server()
        text = 'Page one. ' + 'Δx ' * 4500 + HINT + 'Given y, ' + 'π' * 10000 + ' solve for z.'
        original = pair(text)
        fitted, out = budget.fit(original, 10000, srv.server_port, 'test')
        user = fitted[1]['content']
        self.assertEqual(original, pair(text))
        self.assertEqual(fitted[0], original[0])
        self.assertTrue(user.startswith('Page one.'))
        self.assertIn(HINT + 'Given y, ', user)
        self.assertIn('[excerpt shortened]', user)
        self.assertTrue(user.endswith(' solve for z.'))
        self.assertEqual(out, 10000)
        total = sum(units(m['content']) for m in fitted) + out + 256
        self.assertLessEqual(total, 16384)
        self.assertGreater(total, 16250)
        self.assertLessEqual(len(srv.calls), 8)

    def test_no_redirects_and_malformed_responses_use_safe_byte_limit(self):
        for status, raw in [(307, None), (404, None), (200, b'not JSON'),
                            (200, b'{"tokens":[true]}'), (200, b'{"tokens":[]}')]:
            with self.subTest(status=status, raw=raw):
                srv = self.server(status, raw)
                source = pair('Start ' + '💡' * 7000 + HINT + 'Find velocity.')
                fitted, out = budget.fit(source, 4096, srv.server_port, 'test')
                self.assertEqual(len(srv.calls), 1)
                self.assertEqual(out, 4096)
                self.assertTrue(fitted[1]['content'].startswith('Start '))
                self.assertTrue(fitted[1]['content'].endswith(HINT + 'Find velocity.'))
                self.assertLessEqual(sum(len(m['content'].encode()) for m in fitted) + out + 256, 16384)

    def test_unavailable_engine_and_excess_output(self):
        source = pair('Do not drop the whole question. ' * 600)
        with patch.object(budget.http.client, 'HTTPConnection', side_effect=TimeoutError()):
            fitted, cap = budget.fit(source, 60000, 1, 'test', 4096)
            self.assertGreater(cap, 0)
            self.assertGreaterEqual(len(fitted[1]['content']), 500)
            self.assertLessEqual(sum(len(m['content'].encode()) for m in fitted) + cap + 256, 4096)
            with self.assertRaises(ValueError):
                budget.fit(source, 1, 1, 'test', 128)

    def test_smaller_window_keeps_a_reasonable_completion(self):
        srv = self.server()
        source = pair('Page one. ' * 700 + HINT + 'Compute the speed.')
        source[0]['content'] = 'Use SI units. ' * 51
        fitted, output = budget.fit(source, 128, srv.server_port, 'test', 1024)
        self.assertEqual(output, 128)
        self.assertTrue(fitted[1]['content'].endswith(HINT + 'Compute the speed.'))
        self.assertLessEqual(sum(units(m['content']) for m in fitted) + output + 256, 1024)

    def test_invalid_output_limit(self):
        for value in [True, -1, 0, 2.5]:
            with self.assertRaises(ValueError):
                budget.fit(pair('test'), value, 1, 'test')


if __name__ == '__main__':
    unittest.main()
