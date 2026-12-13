"""Exercise the archive and both authenticated tutor clients using synthetic data."""
import base64
import http.client
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import dashboard_store as store
import harness
import photo_clean
import test_answer_review as transport
import test_send_photo as photos
import test_vault as storage
import vault


class LocalArchive(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, SOLVEALOUD_HOME=temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.quest = {'id': 'sample', 'title': 'Calculus', 'pages': ['two words', 'page two']}
        self.image = {'page': 2, 'data': store.JPEG_PREFIX + base64.b64encode(photos.JPEG).decode('ascii')}
        self.capture = {'title': 'Sample chapter', 'source': 'glasses', 'pages': ['first page', ''],
                        'subject': 'Astronomy', 'tags': ['Week 1', 'stars'], 'images': [self.image]}


class ArchiveTests(LocalArchive):
    def test_images_organization_and_deletion(self):
        created = store.create(self.capture)
        key = created['id']
        self.assertEqual(created['images'], [2])
        self.assertEqual(created['words'], 2)
        self.assertEqual(created['tags'], ['Week 1', 'stars'])
        self.assertEqual(store.book(key)['pages'], self.capture['pages'])
        self.assertEqual(store.image(key, 2), photo_clean.jpeg(photos.JPEG))
        self.assertNotIn(b'PrivateExample', store.image(key, 2))
        with self.assertRaises(KeyError):
            store.image(key, 1)
        edits = store.edit({'id': key, 'subject': '', 'title': 'Calculus', 'tags': ['new', ' new ']})
        self.assertEqual(edits['subject'], 'Mathematics')
        self.assertEqual(edits['tags'], ['new'])
        store.extract({'id': key, 'text': 'first page', 'revision': created['revision']})
        store.quiz({'id': key, 'correct': 2, 'total': 3})
        events = store.overview()['events']
        self.assertEqual((events[0]['task'], events[0]['correct'], events[0]['total']), ('score', 2, 3))
        self.assertEqual((events[1]['task'], events[1]['latencyMs']), ('extract', 0))
        self.assertEqual(store.rate({'id': events[1]['id'], 'rating': 5}), {'ok': True})
        self.assertEqual(store.book(key)['summaries'][0]['rating'], 5)
        with self.assertRaises(KeyError):
            store.rate({'id': events[0]['id'], 'rating': 3})
        self.assertTrue(store.delete(key)['deleted'])
        self.assertFalse(store.delete(key)['deleted'])
        self.assertEqual(store.overview(), {'books': [], 'events': [], 'eventCount': 0})
        with harness.database() as db:
            for table in ('book', 'page', 'study_image', 'study_book', 'study_event'):
                self.assertEqual(db.execute(f'SELECT count(*) FROM {table}').fetchone()[0], 0)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_malformed_payloads_are_atomic(self):
        for bad in ({'id': 'userProvided'}, {'source': 'quest'}, {'title': ''}, {'subject': 'x' * 81},
                    {'tags': ['x'] * 13}, {'tags': 'review'}, {'pages': ['x' * 2000001]},
                    {'pages': ['', ''], 'images': []}, {'images': [self.image] * 2},
                    {'images': [dict(self.image, page=True)]}, {'images': [dict(self.image, page=3)]},
                    {'images': [dict(self.image, data=store.JPEG_PREFIX + 'QQ==')]},
                    {'images': [dict(self.image, data=store.JPEG_PREFIX + 'A' * 2000004)]}):
            with self.assertRaises(ValueError):
                store.create(dict(self.capture, **bad))
        self.assertEqual(store.overview()['books'], [])
        key = store.create(self.capture)['id']
        for correct, total in ((2, 1), (-1, 2), (True, 1), (0, 0), (0, 10001)):
            with self.assertRaises(ValueError):
                store.quiz({'id': key, 'correct': correct, 'total': total})
        for text in ('', 'x' * 24001, 'private</think>'):
            with self.assertRaises(ValueError):
                store.extract({'id': key, 'text': text})
        for rating in (-1, 0, True, 6):
            with self.assertRaises(ValueError):
                store.rate({'id': 1, 'rating': rating})
        self.assertEqual(store.overview()['eventCount'], 0)

    def test_revision_snapshot_and_quest_resync(self):
        harness.sync(self.quest)
        key = self.quest['id']
        original = store.edit({'id': key, 'tags': ['practice']})
        self.assertEqual(original['subject'], 'Mathematics')
        store.extract({'id': key, 'text': 'A' * 300})
        self.assertEqual(store.overview()['books'][0]['latestSummary'], 'A' * 240)
        harness.sync(self.quest)
        self.assertEqual(store.book(key)['revision'], original['revision'])
        self.assertTrue(store.book(key)['summaries'][0]['current'])
        turn = store.Turn(False)
        turn.read(key, 'summary')
        harness.sync(dict(self.quest, pages=['replacement']))
        turn.save('stale answer', {'topics': []}, 'none')
        current = store.book(key)
        self.assertEqual(current['summaryCount'], 1)
        self.assertFalse(current['summaries'][0]['current'])
        self.assertEqual(current['latestSummary'], '')
        self.assertEqual(current['summaries'][0]['sourceWords'], 4)
        self.assertEqual(current['tags'], ['practice'])
        self.assertEqual(current['words'], 1)
        with self.assertRaises(ValueError):
            store.extract({'id': key, 'text': 'stale', 'revision': original['revision']})
        turn.read(key, 'summary')
        harness.sync({'id': key, 'deleted': True})
        harness.sync(dict(self.quest, pages=['replacement']))
        turn.save('old reply', {'topics': []}, 'none')
        self.assertEqual(store.overview()['eventCount'], 0)

    def test_overview_excludes_full_replies_and_limits_history(self):
        key = store.create(self.capture)['id']
        for i in range(4):
            store.extract({'id': key, 'text': f'extract {i}'})
        with patch.object(store, 'EVENT_LIMIT', 2), patch.object(store, 'SUMMARY_LIMIT', 1):
            data = store.overview()
            self.assertEqual(data['eventCount'], 4)
            self.assertEqual(len(data['events']), 2)
            self.assertNotIn('text', data['events'][0])
            self.assertNotIn('pages', data['books'][0])
            self.assertEqual(data['books'][0]['summaryCount'], 4)
            self.assertEqual([s['text'] for s in store.book(key)['summaries']], ['extract 3'])

    def test_quest_alias_and_subject_survive_repeated_sync(self):
        harness.sync(self.quest)
        key = self.quest['id']
        store.edit({'id': key, 'title': 'Probability homework'})
        harness.sync(self.quest)
        reading = store.book(key)
        self.assertEqual((reading['title'], reading['subject']), ('Probability homework', 'Statistics'))
        store.edit({'id': key, 'subject': 'Methods'})
        harness.sync(dict(self.quest, pages=['Photosynthesis']))
        self.assertEqual(store.book(key)['subject'], 'Methods')

    def test_failed_protected_insert_rolls_back(self):
        api = storage.MockDPAPI()
        with patch.object(vault, '_WINDOWS', True), patch.object(vault, '_dpapi', api):
            key = store.create(self.capture)['id']
            api.fail_if = b'Missing field'
            with self.assertRaises(vault.VaultError):
                store.extract({'id': key, 'text': 'Missing field'})
            self.assertEqual(store.overview()['events'], [])
            self.assertEqual(store.book(key)['summaryCount'], 0)

    def test_windows_migration_and_row_binding(self):
        with patch.object(vault, '_WINDOWS', False):
            key = store.create(self.capture)['id']
            turn = store.Turn(True)
            turn.read(key, 'summary')
            turn.save('Protected explanation', {'topics': ['Calculus']}, 'none')
        api = storage.MockDPAPI()
        with patch.object(vault, '_WINDOWS', True), patch.object(vault, '_dpapi', api):
            self.assertEqual(store.book(key)['summaries'][0]['text'], 'Protected explanation')
            self.assertEqual(store.overview()['events'][0]['topic'], 'Calculus')
            self.assertEqual(store.image(key, 2), photo_clean.jpeg(photos.JPEG))
            with harness.database() as db:
                rows = [db.execute('SELECT metadata FROM study_book').fetchone()[0],
                        db.execute('SELECT data FROM study_image').fetchone()[0],
                        *db.execute('SELECT topic,summary FROM study_event').fetchone()]
                self.assertTrue(all(isinstance(field, bytes) and field.startswith(vault._TAG) for field in rows))
                with self.assertRaises(vault.VaultError):
                    vault.unseal('summary:' + key, 2, rows[-1])
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("UPDATE study_event SET summary='bad'")
            for value in (b'Protected explanation', b'Astronomy', b'Calculus', b'Week 1'):
                self.assertNotIn(value, harness.db_path().read_bytes())
            api.user = 'someone else'
            with self.assertRaises(vault.VaultError):
                store.delete(key)


class TutorTests(LocalArchive):
    def setUp(self):
        super().setUp()
        self.code = '123456789012'
        self.desktop = secrets.token_hex(24)
        self.engine = secrets.token_hex(24)
        self.model = ThreadingHTTPServer((harness.HOST, 0), transport.Engine)
        self.model.expected = 'Bearer ' + self.engine
        self.model.calls = []
        self.model.replies = []
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        self.addCleanup(self.model.server_close)
        self.addCleanup(self.model.shutdown)
        self.bridge = harness.start_bridge(self.code, 0, self.model.server_port,
                                           engine_key=self.engine, desktop_key=self.desktop)
        self.addCleanup(self.bridge.shutdown)

    def send(self, payload, token, path=harness.ROUTE):
        conn = http.client.HTTPConnection(harness.HOST, self.bridge.server_port, timeout=8)
        try:
            conn.request('POST', path, json.dumps(payload), {'Authorization': 'Bearer ' + token})
            with conn.getresponse() as r:
                return r.status, r.read()
        finally:
            conn.close()

    def ask(self, key, task, replies, token=None, question='Prompt text is private'):
        self.model.replies = list(replies)
        return self.send({'solvealoud': {'id': key, 'task': task, 'origin': 'desktop'},
                          'messages': [{'role': 'user', 'content': question}]}, token or self.code)

    def test_trust_boundary_and_dashboard_chat(self):
        key = store.create(self.capture)['id']
        for token in ('', '123456789012', self.engine):
            with self.assertRaises(ValueError):
                harness.start_bridge(self.code, 0, engine_key=self.engine, desktop_key=token)
        self.assertEqual(self.ask(key, 'summary', [transport.wire('private')])[0], 400)
        # Neither the old field name nor a caller-supplied origin can upgrade a
        # paired headset token into permission to read a desktop import.
        legacy = {'lumen': {'id': key, 'task': 'summary', 'origin': 'desktop'},
                  'messages': [{'role': 'user', 'content': '[[LUMEN_REQUEST]]Student request: Summary'}]}
        self.assertEqual(self.send(legacy, self.code)[0], 400)
        self.assertEqual(self.send({'id': key, 'deleted': True}, self.code, '/v1/reading')[0], 400)
        self.assertEqual(self.send(dict(self.quest, id=key), self.code, '/v1/reading')[0], 400)
        self.assertEqual(self.send(self.quest, self.desktop, '/v1/reading')[0], 401)
        self.assertEqual(self.model.calls, [])
        status, _ = self.ask(key, 'summary', [transport.wire('<think>hidden</think>Visible text')], self.desktop)
        self.assertEqual(status, 200)
        self.assertEqual(store.book(key)['summaries'][0]['text'], 'Visible text')
        self.assertEqual(store.overview()['events'][0]['origin'], 'desktop')
        status, body = self.ask(key, 'ask', [], self.desktop, 'Just the answer: What is the average speed of the red row?')
        self.assertEqual(status, 503)
        self.assertEqual(store.overview()['eventCount'], 1)

    def test_real_bridge_records_only_completed_visible_content_once(self):
        self.assertEqual(self.send(self.quest, self.code, '/v1/reading')[0], 200)
        key = self.quest['id']
        for reply in (transport.wire('partial', finish='length'), transport.wire('private</think>'),
                      transport.wire('truncated')[:-18], transport.wire('x' * 45001)):
            self.assertEqual(self.ask(key, 'summary', [reply])[0], 200)
        with patch.object(harness, 'MAX_SSE', 64):
            _, body = self.ask(key, 'summary', [transport.wire('large')])
            self.assertNotIn(b'[DONE]', body)
        self.assertEqual(store.overview()['events'], [])
        self.ask(key, 'summary', [transport.wire('<thi', 'nk>hidden</think>Two words')])
        self.ask(key, 'quiz', [transport.wire('SymPy caught an error in the draft. Private mock question')])
        self.ask(key, 'verify', [transport.wire('Private draft'), transport.wire('{"status":"agree","detail":"OK"}')],
                 self.desktop, 'Check my reasoning')
        events = store.overview()['events']
        self.assertEqual([e['task'] for e in events], ['verify', 'quiz', 'summary'])
        self.assertEqual([e['check'] for e in events], ['agreed', 'none', 'none'])
        self.assertEqual([e['origin'] for e in events], ['desktop', 'quest', 'quest'])
        self.assertEqual((events[-1]['sourceWords'], events[-1]['words']), (4, 2))
        self.assertEqual(store.book(key)['summaries'][0]['text'], 'Two words')
        for value in (b'hidden', b'Private mock question', b'Private draft', b'Prompt text is private',
                      self.desktop.encode(), self.engine.encode()):
            self.assertNotIn(value, harness.db_path().read_bytes())

    def test_exact_answer_and_independent_check(self):
        table = '```text\nColumns ["Name","Distance (m)","Time (s)"]\nRow 1 ["Red","10","5"]\n```'
        key = store.create({'title': 'Speed', 'pages': [table], 'source': 'table'})['id']
        q = 'What is the average speed of the red row?'
        status, body = self.ask(key, 'ask', [], self.desktop, 'Just the answer: ' + q)
        self.assertEqual(status, 200)
        self.assertIn(b'"finish_reason":"stop"', body)
        self.assertIn(b'2 m/s', body)
        self.assertEqual(self.model.calls, [])
        self.ask(key, 'ask', [transport.wire('2 m/s')], self.desktop, q)
        self.assertEqual([e['check'] for e in store.overview()['events']], ['verified', 'exact'])

    def test_checked_labels_come_from_review_not_the_draft(self):
        harness.sync(self.quest)
        for status in ('issue', 'uncertain'):
            draft = transport.wire('Qwen’s second pass agreed. No formal check.')
            verdict = transport.wire(json.dumps({'status': status, 'detail': 'Recheck units.'}))
            self.ask(self.quest['id'], 'verify', [draft, verdict])
        self.assertEqual([e['check'] for e in store.overview()['events']], ['unverified', 'flagged'])


if __name__ == '__main__':
    unittest.main()
