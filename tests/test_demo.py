"""Exercise the real temporary dashboard without opening a browser or a user archive."""
from contextlib import closing, redirect_stdout
import http.client
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import demo
import harness


class DesktopDemo(unittest.TestCase):
    def request(self, server, path, payload=None, authenticated=True, status=200):
        headers = {'Authorization': 'Bearer ' + server.url.split('#')[1]} if authenticated else {}
        body = None
        if payload is not None:
            headers.update({'Content-Type': 'application/json', 'Origin': server.origin})
            body = json.dumps(payload)
        with closing(http.client.HTTPConnection(*server.server_address, timeout=5)) as conn:
            conn.request('POST' if payload is not None else 'GET', path, body, headers)
            with conn.getresponse() as response:
                self.assertEqual(response.status, status)
                raw = response.read()
                return json.loads(raw) if path.startswith('/api/') else raw

    def test_live_dashboard_and_isolated_writes(self):
        with TemporaryDirectory() as root, patch.dict(os.environ, SOLVEALOUD_HOME=root):
            # Even opening this file as a normal archive would fail.
            real = Path(root) / 'readings.sqlite3'
            real.write_bytes(b'do not open')
            with demo.session() as server:
                temporary = harness.db_path().parent
                self.assertNotEqual(temporary, real.parent)
                self.assertEqual(server.server_address[0], '127.0.0.1')
                for path in ('/', '/index.html'):
                    html = self.request(server, path, authenticated=False)
                    self.assertIn(b'Temporary demo', html)
                    self.assertIn(b'/app.js', html)
                self.request(server, '/api/overview', authenticated=False, status=401)
                state = self.request(server, '/api/overview')
                self.assertFalse(state['tutor'])
                self.assertEqual(len(state['books']), 5)
                self.assertTrue({'Mathematics', 'Physics'} <= {b['subject'] for b in state['books']})
                self.assertEqual({e['task'] for e in state['events']}, {'score', 'extract'})
                self.assertTrue(all(e['origin'] == 'demo' for e in state['events']))
                scores = [e for e in state['events'] if e['task'] == 'score']
                self.assertTrue(all(0 <= e['correct'] <= e['total'] for e in scores))
                self.assertGreater(len({e['at'] for e in scores}), 20)
                for book in state['books']:
                    self.assertIn('demo', book['tags'])
                    reading = self.request(server, '/api/book/' + book['id'])
                    extract, = reading['summaries']
                    for i, page in enumerate(reading['pages'], 1):
                        self.assertIn(f'{page.splitlines()[0]} [p. {i}]', extract['text'])
                report = self.request(server, '/api/benchmarks')
                self.assertEqual(report['local'], [])
                self.assertEqual(report['trends'], [])
                self.request(server, '/api/quiz', {'id': book['id'], 'correct': 1, 'total': 1})
                self.assertEqual(self.request(server, '/api/overview')['eventCount'], state['eventCount'] + 1)
                self.assertFalse(server.daemon_threads)
            self.assertFalse(temporary.exists())
            self.assertEqual(harness.db_path(), real)
            self.assertEqual(real.read_bytes(), b'do not open')
            self.assertEqual(list(Path(root).iterdir()), [real])

    def test_failure_restores_legacy_override_and_removes_partial_demo(self):
        with TemporaryDirectory() as root, patch.dict(os.environ, LUMEN_HOME=root):
            os.environ.pop('SOLVEALOUD_HOME', None)
            seen = []

            def fail(_payload):
                seen.append(harness.db_path())
                raise OSError('simulated failure')

            with patch.object(demo.store, 'extract', side_effect=fail), self.assertRaises(OSError):
                with demo.session():
                    self.fail('The broken demo must not start.')
            self.assertNotIn('SOLVEALOUD_HOME', os.environ)
            self.assertEqual(harness.db_path().parent, Path(root))
            self.assertFalse(seen[0].parent.exists())
            self.assertFalse(list(Path(root).iterdir()))

    def test_no_open_and_enter_to_finish(self):
        output = io.StringIO()
        with patch.object(sys, 'argv', ['demo.py', '--no-open']), patch.object(demo.webbrowser, 'open') as launch:
            with patch('builtins.input', return_value=''), redirect_stdout(output):
                demo.main()
        launch.assert_not_called()
        self.assertIn('http://127.0.0.1:', output.getvalue())


if __name__ == '__main__':
    unittest.main()
