"""Exercise the dashboard over HTTP with a temporary vault and ephemeral ports."""
from base64 import b64encode
from contextlib import ExitStack, closing
import http.client
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import dashboard_server as app
from examples.glasses_client import Adapter
import glasses_port
import harness
import photo_clean
from test_answer_review import Engine, wire
from test_send_photo import JPEG
from test_table_rate import ASK, HEADERS, table


class DashboardHTTP(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        folder = self.stack.enter_context(TemporaryDirectory())
        self.stack.enter_context(patch.dict(os.environ, SOLVEALOUD_HOME=folder))

    def serve(self, **options):
        self.server = app.Dashboard(**options)
        self.server.port = glasses_port.Port(port=0)
        self.assertEqual(self.server.server_address[0], '127.0.0.1')
        self.assertTrue(self.server.url.startswith(self.server.origin + '/#'))
        self.token = self.server.url.partition('#')[2]
        self.assertRegex(self.token, '^[0-9a-f]{64}$')
        Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.stack.callback(self.server.shutdown)

    def request(self, path, payload=None, status=200, **headers):
        opts = {'Authorization': 'Bearer ' + self.token}
        if payload is not None:
            opts.update({'Content-Type': 'application/json', 'Origin': self.server.origin})
            if not isinstance(payload, bytes):
                payload = json.dumps(payload).encode()
        opts.update(headers)
        with closing(http.client.HTTPConnection(*self.server.server_address, timeout=10)) as conn:
            conn.request('GET' if payload is None else 'POST', path, payload,
                         {k: v for k, v in opts.items() if v is not None})
            with conn.getresponse() as response:
                raw = response.read()
                self.assertEqual(response.status, status, path)
                self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                self.assertIsNone(response.getheader('Access-Control-Allow-Origin'))
                self.assertNotIn(self.token.encode(), raw)
                self.assertEqual(response.getheader('X-Content-Type-Options'), 'nosniff')
                return response.headers, raw

    def api(self, endpoint, payload=None, status=200, **headers):
        meta, raw = self.request('/api/' + endpoint, payload, status, **headers)
        self.assertEqual(meta.get_content_type(), 'application/json')
        data = json.loads(raw)
        if status >= 400:
            self.assertIn('error', data)
        return data

    def test_private_browser_boundary(self):
        self.serve()
        meta, _ = self.request('/', Authorization=None)
        self.assertIn("default-src 'self'", meta['Content-Security-Policy'])
        self.assertIn("frame-ancestors 'none'", meta['Content-Security-Policy'])
        self.assertNotIn("'unsafe-eval'", meta['Content-Security-Policy'])
        self.assertIn('camera=(self)', meta['Permissions-Policy'])
        self.assertEqual(meta['Referrer-Policy'], 'no-referrer')
        self.assertEqual(meta['Cross-Origin-Resource-Policy'], 'same-origin')
        for path in ['/fallback.js', '/voice.js', '/vendor/pdf.min.mjs']:
            meta, raw = self.request(path, Authorization=None)
            self.assertIn('javascript', meta.get_content_type())
            self.assertTrue(raw)
        self.request('/dashboard_server.py', status=404)
        self.request('/', status=403, Host='example.invalid')
        self.api('overview', status=403, Origin='null')
        self.api('overview', status=403, **{'Sec-Fetch-Site': 'cross-site'})
        self.api('overview', status=401, Authorization=None)
        self.api('enable', {}, 401, Authorization='Bearer wrong')
        self.api('enable', {}, 403, Origin=None)
        self.api('enable', {}, 403, Origin='https://example.invalid')
        self.assertFalse(self.api('devices')['enabled'])
        self.api('create', b'{}', 415, **{'Content-Type': 'text/plain'})
        self.api('create', b'{}', 413, **{'Content-Length': str(app.MAX_REQUEST + 1)})
        self.api('create', b'[1]', 400)
        self.api('create', b'{', 400)
        self.assertFalse(self.api('overview')['books'])
        self.assertTrue(self.api('benchmarks')['published'])

    def test_desktop_offline_workflow(self):
        self.serve()
        self.assertFalse(self.api('overview')['tutor'])
        self.api('chat', {}, 409)
        image = {'page': 1, 'data': 'data:image/jpeg;base64,' + b64encode(JPEG).decode()}
        pages = ['Un résumé de la leçon.', 'Page 2']
        source = self.api('create', {'source': 'camera', 'title': 'Lesson', 'images': [image], 'pages': pages})
        key = source['id']
        self.assertEqual(source['images'], [1])
        photo = '/api/image/' + key + '/1'
        self.request(photo, status=401, Authorization=None)
        meta, data = self.request(photo)
        self.assertEqual(meta.get_content_type(), 'image/jpeg')
        self.assertEqual(data, photo_clean.jpeg(JPEG))
        self.api('edit', {'id': key, 'title': 'Unit 1', 'tags': ['final'], 'subject': 'French'})
        self.api('extract', {'id': key, 'text': 'Résumé', 'revision': source['revision']})
        event = self.api('overview')['events'][0]
        self.assertEqual(event['task'], 'extract')
        self.api('rate', {'id': event['id'], 'rating': 6}, 400)
        self.api('rate', {'id': event['id'], 'rating': 4})
        self.api('quiz', {'id': key, 'correct': 4, 'total': 5})
        result = self.api('overview')['events'][0]
        self.assertEqual((result['correct'], result['total']), (4, 5))
        book = self.api('book/' + key)
        self.assertEqual((book['title'], book['subject'], book['tags']), ('Unit 1', 'French', ['final']))
        self.assertEqual(book['pages'], pages)
        self.assertEqual(book['summaries'][0]['rating'], 4)
        self.assertEqual(book['latestSummary'], 'Résumé')
        self.assertTrue(self.api('delete', {'id': key})['deleted'])
        self.api('book/' + key, status=404)
        self.request(photo, status=404)
        self.assertEqual(self.api('overview')['eventCount'], 0)

    def test_adapter_needs_explicit_delivery(self):
        self.serve()
        session = self.api('enable', {})
        adapter = Adapter(session['token'], session['port'])
        receipt = adapter.capture(text='Read this')
        status = self.api('overview')
        self.assertTrue(status['glasses']['pending'])
        self.assertNotIn(session['token'], json.dumps(status))
        self.assertEqual(self.api('take', {})['id'], receipt)
        self.assertIsNone(self.api('take', {}))
        self.assertFalse(self.api('overview')['books'])
        self.assertIsNone(adapter.answer(receipt))
        self.assertTrue(self.api('reply', {'id': receipt, 'text': 'Approved'})['ok'])
        self.assertEqual(adapter.answer(receipt), 'Approved')
        self.api('disable', {})
        self.assertFalse(self.api('devices')['enabled'])

    def test_tutor_exact_summary_and_interrupted_turns(self):
        model = self.stack.enter_context(ThreadingHTTPServer((harness.HOST, 0), Engine))
        engine_key, desktop_key = secrets.token_hex(24), secrets.token_hex(24)
        model.expected, model.calls = 'Bearer ' + engine_key, []
        model.replies = [wire('<think>private</think>', 'Cart trial [p. 1].'),
                         wire('Partial', finish='length'), wire('<think>broken')]
        Thread(target=model.serve_forever, args=(0.05,), daemon=True).start()
        self.stack.callback(model.shutdown)
        bridge = harness.start_bridge('123456781234', 0, model.server_port,
                                      engine_key=engine_key, desktop_key=desktop_key)
        self.stack.callback(bridge.shutdown)
        self.serve(bridge=bridge.server_port, key=desktop_key)
        self.assertTrue(self.api('overview')['tutor'])
        page = table(HEADERS, [['Cart', '36', '9']])
        book = self.api('create', {'source': 'table', 'title': 'Trials', 'pages': [page]})
        body = {'id': book['id'], 'revision': book['revision'], 'task': 'ask', 'question': 'Answer only: ' + ASK}
        self.assertIn('4 m/s', self.api('chat', body)['text'])
        self.assertEqual(model.calls, [])
        self.assertEqual(self.api('overview')['events'][0]['check'], 'exact')
        body.update(task='summary', question='What happened?')
        reply = self.api('chat', body)
        self.assertEqual(reply['text'], 'Cart trial [p. 1].')
        self.assertFalse(reply['partial'])
        self.assertIn(page, model.calls[0]['messages'][1]['content'])
        self.assertTrue(self.api('chat', body)['partial'])
        self.api('chat', body, 502)
        final = self.api('book/' + book['id'])
        self.assertEqual(final['summaryCount'], 1)
        self.assertEqual(final['summaries'][0]['text'], reply['text'])
        self.assertEqual(final['summaries'][0]['origin'], 'desktop')
        self.assertEqual(self.api('overview')['eventCount'], 2)
        for hidden in ('private', 'hidden', 'Partial', desktop_key, engine_key, body['question']):
            self.assertNotIn(hidden, json.dumps(final))


if __name__ == '__main__':
    unittest.main()
