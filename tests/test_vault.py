"""Storage compatibility, Windows profile boundaries and migration atomicity."""
import contextlib
import os
from pathlib import Path
import sqlite3
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import harness
import vault


class MockDPAPI:
    """Opaque handles only. Never pretend to implement a cipher in the test."""
    def __init__(self):
        self.user = 'original'
        self.records = {}
        self.fail_if = None

    def __call__(self, raw, context, decrypt):
        if decrypt:
            entry = self.records.get(raw)
            if entry is None or entry[:2] != (self.user, context):
                raise vault.VaultError('Wrong user or row.')
            return entry[2]
        if self.fail_if and self.fail_if in raw:
            raise vault.VaultError('Protection failed.')
        handle = len(self.records).to_bytes(8, 'big')
        self.records[handle] = self.user, context, raw
        return handle


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / 'readings'
        env = patch.dict(os.environ, SOLVEALOUD_HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        self.path = harness.db_path()
        self.book = {'id':'R1', 'title':'Personal course title', 'pages':['private reading Ω','', 'last page 🔬']}

    def windows(self):
        self.api = MockDPAPI()
        for p in (patch.object(vault, '_WINDOWS', True), patch.object(vault, '_dpapi', self.api)):
            p.start()
            self.addCleanup(p.stop)

    def values(self):
        with contextlib.closing(sqlite3.connect(str(self.path))) as db:
            title = db.execute('SELECT title FROM book').fetchone()
            pages = db.execute('SELECT body FROM page ORDER BY n').fetchall()
            return [title[0]] + [x[0] for x in pages]

    def legacy(self):
        self.home.mkdir()
        with contextlib.closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute('CREATE TABLE book(id TEXT PRIMARY KEY, title TEXT, updated INTEGER)')
            db.execute('CREATE TABLE page(id TEXT REFERENCES book(id) ON DELETE CASCADE, n INTEGER, body TEXT, PRIMARY KEY(id,n))')
            db.execute('INSERT INTO book VALUES(?,?,123)',('R1',self.book['title']))
            db.executemany('INSERT INTO page VALUES(?,?,?)',
                           [('R1',i,s) for i,s in enumerate(self.book['pages'],1)])

    def test_reopen_pre_rename_dpapi_profile_with_original_format(self):
        self.windows()
        self.legacy()
        # Build the original format directly, without using today's seal()
        # helper or constants. The profile, row binding and marker must survive.
        marker = b'Lumen/DPAPI/v1\0'

        def old_value(text, scope):
            return marker + self.api(marker + text.encode(), marker + scope, False)

        with contextlib.closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute('CREATE TABLE lumen_vault(singleton INTEGER PRIMARY KEY, owner BLOB NOT NULL)')
            owner = old_value('Lumen reading archive v1', b'-1:')
            db.execute('INSERT INTO lumen_vault VALUES(1,?)', (owner,))
            db.execute('UPDATE book SET title=?', (old_value(self.book['title'], b'0:R1'),))
            for i, page in enumerate(self.book['pages'], 1):
                db.execute('UPDATE page SET body=? WHERE n=?', (old_value(page, f'{i}:R1'.encode()), i))
        encrypted = self.values()
        self.assertEqual(harness.load('R1'), self.book['pages'])
        self.assertEqual(vault.unseal('R1', 0, encrypted[0]), self.book['title'])
        self.assertEqual(self.values(), encrypted)
        self.api.user = 'different'
        with self.assertRaises(vault.VaultError):
            harness.sync(dict(self.book, pages=['replacement']))
        self.assertEqual(self.values(), encrypted)

    def test_round_trip_and_no_plaintext(self):
        self.windows()
        harness.sync(self.book)
        self.assertEqual(harness.load('R1'),self.book['pages'])
        fields = self.values()
        self.assertTrue(all(isinstance(x,bytes) and x.startswith(vault._TAG) for x in fields))
        self.assertEqual(vault.unseal('R1',0,fields[0]),self.book['title'])
        for bad in (fields[2], b'corrupt', fields[1][:-1], 'plaintext'):
            with self.assertRaises(vault.VaultError):
                vault.unseal('R1',1,bad)
        with self.assertRaises(vault.VaultError):
            vault.unseal('R2',1,fields[1])
        self.assertNotIn(b'private reading',self.path.read_bytes())
        self.assertNotIn(b'Personal course title',self.path.read_bytes())

    def test_wrong_user_cannot_load_overwrite_or_delete(self):
        self.windows()
        harness.sync(self.book)
        self.api.user = 'other'
        with self.assertRaises(vault.VaultError):
            harness.load('R1')
        for request in (dict(self.book,pages=['replacement']), {'id':'R1','deleted':True}):
            with self.assertRaises(vault.VaultError):
                harness.sync(request)
        self.api.user = 'original'
        self.assertEqual(harness.load('R1'),self.book['pages'])

    def test_migration_rolls_back_and_retries(self):
        self.legacy()
        self.windows()
        self.api.fail_if = b'last page'
        with self.assertRaises(vault.VaultError):
            harness.load('R1')
        self.assertEqual(self.values(),[self.book['title']]+self.book['pages'])
        self.api.fail_if = None
        self.assertEqual(harness.load('R1'),self.book['pages'])
        encrypted = self.values()
        self.assertTrue(all(isinstance(x,bytes) for x in encrypted))
        self.assertEqual(harness.load('R1'),self.book['pages'])
        self.assertEqual(self.values(),encrypted)
        with contextlib.closing(sqlite3.connect(str(self.path))) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE page SET body='plaintext'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT OR REPLACE INTO book VALUES('R1','plaintext',0)")
        with patch.object(vault, '_WINDOWS', False), self.assertRaises(vault.VaultError):
            harness.sync(self.book)

    def test_failed_write_preserves_existing_data(self):
        self.windows()
        harness.sync(self.book)
        self.api.fail_if = b'unavailable'
        with self.assertRaises(vault.VaultError):
            harness.sync(dict(self.book,pages=['updated','unavailable']))
        self.assertEqual(harness.load('R1'),self.book['pages'])

    @unittest.skipIf(os.name == 'nt','POSIX permissions')
    def test_posix_private_file_and_legacy_permissions(self):
        harness.sync(self.book)
        self.assertEqual(self.values(),[self.book['title']]+self.book['pages'])
        self.assertEqual(stat.S_IMODE(self.home.stat().st_mode),0o700)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode),0o600)
        self.path.chmod(0o644)
        self.assertEqual(harness.load('R1'),self.book['pages'])
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode),0o600)

    @unittest.skipUnless(os.name == 'nt','Real DPAPI requires Windows')
    def test_real_dpapi_roundtrip(self):
        harness.sync(self.book)
        self.assertEqual(harness.load('R1'),self.book['pages'])
        self.assertEqual(vault.unseal('R1',0,self.values()[0]),self.book['title'])
        with self.assertRaises(vault.VaultError):
            vault.unseal('R2',0,self.values()[0])


if __name__ == '__main__':
    unittest.main()
