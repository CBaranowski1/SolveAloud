"""Local study history in the existing SolveAloud archive, with book-scoped deletion.

Only final summaries are retained as text. A tutor turn is bound to the exact
reading revision loaded at its start. No user questions, other replies, engine
packets, private reasoning or authentication credentials belong in this store.
"""
import base64
import hashlib
import json
import re
import secrets
import time

import answer_review
import photo_clean
import vault


EVENT_LIMIT = 10000
SUMMARY_LIMIT = 50
JPEG_PREFIX = 'data:image/jpeg;base64,'
SOURCES = ('camera', 'image', 'text', 'pdf', 'table', 'glasses')
SUBJECTS = {
    'Physics': r'physics|velocity|momentum|acceleration|thermodynamics|electromagnetism|kinematics|newtons?|quantum',
    'Computer science': r'programming|computer science|algorithms?|recursion|python|javascript|compiler|pseudocode|data structures?',
    'Chemistry': r'chemistry|molecules?|atoms?|stoichiometry|reactants?|molarity|oxidation',
    'Biology': r'biology|dna|rna|mitosis|photosynthesis|genetics|enzymes?|organisms?',
    'Statistics': r'statistics|probability|variance|regression|standard deviation|confidence interval|hypothesis test',
    'Mathematics': r'mathematics|math|calculus|algebra|geometry|derivatives?|integrals?|theorems?|equations?|matri(?:x|ces)|eigenvalues?|limits?|trigonometry',
    'History': r'history|historical|century|dynasty|revolution|empire',
    'Literature': r'literature|novel|poetry|narrator|metaphor|protagonist',
}


def _database():
    # harness also calls prepare() when opening the archive for a Quest sync.
    from harness import database
    return database()


def _require(condition):
    if not condition:
        raise ValueError('Invalid reading or study data.')


def _id(key):
    from harness import valid_id
    _require(valid_id(key))
    return key


def _one(db, sql, params):
    row = db.execute(sql, params).fetchone()
    if row is None:
        raise KeyError('Reading or activity not found.')
    return row


def _pages(db, key):
    return [vault.unseal(key, n, data) for n, data in db.execute(
        'SELECT n,body FROM page WHERE id=? ORDER BY n', (key,))]


def _subject(title, pages):
    sample = ' '.join(p[:1000] for p in pages[:5])
    for text in (title, sample):
        for name, cues in SUBJECTS.items():
            if re.search(r'\b(?:' + cues + r')\b', text, re.I):
                return name
    return 'General'


def _fingerprint(pages):
    # Page boundaries matter for citations. Keep the digest inside sealed metadata.
    digest = hashlib.sha256()
    for page in pages:
        raw = page.encode('utf-8')
        digest.update(len(raw).to_bytes(4, 'big'))
        digest.update(raw)
    return digest.hexdigest()


def _seal_meta(key, data):
    return vault.seal('meta:' + key, 0, json.dumps(data, ensure_ascii=False))


def _meta(key, value):
    return json.loads(vault.unseal('meta:' + key, 0, value))


def _profile(db, key, source, title, pages, subject='', tags=()):
    data = {'subject': subject or _subject(title, pages), 'tags': tags,
            'automatic': not subject, 'fingerprint': _fingerprint(pages)}
    db.execute('INSERT INTO study_book VALUES(?,?,?,?,?)',
               (key, source, secrets.token_hex(16), sum(len(p.split()) for p in pages), _seal_meta(key, data)))


def prepare(db):
    """Install additive tables, protect any imported POSIX fields and index legacy books."""
    db.execute('''CREATE TABLE IF NOT EXISTS study_book(
        id TEXT PRIMARY KEY REFERENCES book(id) ON DELETE CASCADE, source TEXT NOT NULL,
        revision TEXT NOT NULL, words INTEGER NOT NULL, metadata TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS study_image(
        id TEXT, n INTEGER, data TEXT NOT NULL, PRIMARY KEY(id,n),
        FOREIGN KEY(id,n) REFERENCES page(id,n) ON DELETE CASCADE)''')
    db.execute('''CREATE TABLE IF NOT EXISTS study_event(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        book TEXT NOT NULL REFERENCES study_book(id) ON DELETE CASCADE, revision TEXT NOT NULL,
        task TEXT NOT NULL, at INTEGER NOT NULL, latency INTEGER NOT NULL, outcome TEXT NOT NULL,
        words INTEGER NOT NULL, source_words INTEGER NOT NULL, rating INTEGER,
        correct INTEGER, total INTEGER, origin TEXT NOT NULL, topic TEXT, summary TEXT)''')
    db.execute('CREATE INDEX IF NOT EXISTS study_history ON study_event(book,task,id DESC)')
    # A POSIX archive can be moved onto Windows. Do not serve it until both the
    # legacy vault and the additional fields have been protected. Retry failures.
    if vault._WINDOWS and not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='protect_study_book_INSERT_metadata'").fetchone():
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.create_function('protect_study', 3, vault.seal)
            try:
                for table, field, key, number, scope in (
                        ('study_book', 'metadata', 'id', '0', 'meta'),
                        ('study_image', 'data', 'id', 'n', 'image'),
                        ('study_event', 'topic', 'book', 'id', 'topic'),
                        ('study_event', 'summary', 'book', 'id', 'summary')):
                    db.execute(f"""UPDATE {table} SET {field}=protect_study(? || {key},{number},{field})
                                   WHERE typeof({field})='text'""", (scope + ':',))
                    for action in ('INSERT', 'UPDATE'):
                        db.execute(f"""CREATE TRIGGER IF NOT EXISTS protect_{table}_{action}_{field}
                            BEFORE {action} ON {table}
                            WHEN NEW.{field} IS NOT NULL AND typeof(NEW.{field}) <> 'blob'
                            BEGIN SELECT RAISE(ABORT,'Expected a protected study field'); END""")
            finally:
                db.create_function('protect_study', 3, None)
    missing = 'SELECT id,title FROM book WHERE NOT EXISTS (SELECT 1 FROM study_book s WHERE s.id=book.id)'
    if db.execute(missing + ' LIMIT 1').fetchone():
        with db:
            db.execute('BEGIN IMMEDIATE')
            for key, title in db.execute(missing).fetchall():
                _profile(db, key, 'quest', vault.unseal(key, 0, title), _pages(db, key))


def validate_reading(title, pages):
    _require(isinstance(title, str) and len(title) <= 256 and isinstance(pages, list)
             and 1 <= len(pages) <= 4000 and all(isinstance(p, str) for p in pages)
             and sum(map(len, pages)) <= 2000000)


def _write_pages(db, key, pages):
    db.executemany('INSERT INTO page VALUES(?,?,?)',
                   ((key, i, vault.seal(key, i, p)) for i, p in enumerate(pages, 1)))


def _insert(db, key, title, pages, source, subject='', tags=()):
    db.execute('INSERT INTO book VALUES(?,?,?)', (key, vault.seal(key, 0, title), int(time.time())))
    _write_pages(db, key, pages)
    _profile(db, key, source, title, pages, subject, tags)


def sync_quest(db, key, title=None, pages=None):
    """An authenticated headset can update its own readings, never desktop imports."""
    db.execute('BEGIN IMMEDIATE')
    row = db.execute('''SELECT source,title,metadata FROM book JOIN study_book USING(id)
                        WHERE id=?''', (key,)).fetchone()
    _require(not row or row[0] == 'quest')
    if pages is None:
        db.execute('DELETE FROM book WHERE id=?', (key,))
    elif not row:
        _insert(db, key, title, pages, 'quest')
    else:
        meta = _meta(key, row[2])
        digest = _fingerprint(pages)
        changed = digest != meta['fingerprint']
        if not changed and title == vault.unseal(key, 0, row[1]):
            return
        if changed:
            meta['fingerprint'] = digest
            db.execute('DELETE FROM page WHERE id=?', (key,))
            _write_pages(db, key, pages)
            db.execute('UPDATE study_book SET revision=?,words=? WHERE id=?',
                       (secrets.token_hex(16), sum(len(p.split()) for p in pages), key))
        if meta.get('automatic'):
            meta['subject'] = _subject(meta.get('alias', title), pages)
        db.execute('UPDATE study_book SET metadata=? WHERE id=?', (_seal_meta(key, meta), key))
        db.execute('UPDATE book SET title=?,updated=? WHERE id=?',
                   (vault.seal(key, 0, title), int(time.time()), key))


def _label(value, limit):
    _require(isinstance(value, str) and len(value) <= limit and not re.search(r'[\x00-\x1f\x7f]', value))
    return value.strip()


def _tags(values):
    _require(isinstance(values, list) and len(values) <= 12)
    return list(dict.fromkeys(filter(None, (_label(tag, 40) for tag in values))))


def _images(images, count):
    _require(isinstance(images, list) and len(images) <= count)
    total, cleaned = 0, {}
    for item in images:
        _require(isinstance(item, dict) and set(item) == {'page', 'data'})
        n, data = item['page'], item['data']
        _require(type(n) is int and 1 <= n <= count and n not in cleaned and isinstance(data, str)
                 and data.startswith(JPEG_PREFIX) and len(data) <= len(JPEG_PREFIX) + 2000000)
        raw = base64.b64decode(data[len(JPEG_PREFIX):], validate=True)
        total += len(raw)
        _require(len(raw) <= 1500000 and total <= 8000000)
        cleaned[n] = base64.b64encode(photo_clean.jpeg(raw)).decode('ascii')
    return cleaned


def create(payload):
    _require(isinstance(payload, dict) and set(payload) <= {'title', 'pages', 'images', 'source', 'subject', 'tags'})
    title, pages, source = payload.get('title'), payload.get('pages'), payload.get('source')
    validate_reading(title, pages)
    title = _label(title, 256)
    _require(title and source in SOURCES)
    images = _images(payload.get('images', []), len(pages))
    _require(images or any(p.strip() for p in pages))
    key = 'd_' + secrets.token_hex(16)
    with _database() as db:
        _insert(db, key, title, pages, source, _label(payload.get('subject', ''), 80), _tags(payload.get('tags', [])))
        db.executemany('INSERT INTO study_image VALUES(?,?,?)',
                       ((key, n, vault.seal('image:' + key, n, data)) for n, data in images.items()))
        return _books(db, key)[0]


def edit(payload):
    _require(isinstance(payload, dict) and {'id'} < set(payload) <= {'id', 'title', 'tags', 'subject'})
    key = _id(payload['id'])
    with _database() as db:
        db.execute('BEGIN IMMEDIATE')
        title, value, source = _one(db, 'SELECT title,metadata,source FROM book JOIN study_book USING(id) WHERE id=?', (key,))
        meta = _meta(key, value)
        original = vault.unseal(key, 0, title)
        title = meta.get('alias', original)
        if 'title' in payload:
            title = _label(payload['title'], 256)
            _require(title)
            if source == 'quest':
                # Desktop aliases should survive the next sync from the headset.
                if title == original:
                    meta.pop('alias', None)
                else:
                    meta['alias'] = title
            else:
                db.execute('UPDATE book SET title=? WHERE id=?', (vault.seal(key, 0, title), key))
        if 'tags' in payload:
            meta['tags'] = _tags(payload['tags'])
        if 'subject' in payload:
            meta['subject'] = _label(payload['subject'], 80)
            meta['automatic'] = not meta['subject']
        if meta.get('automatic') and ('title' in payload or 'subject' in payload):
            meta['subject'] = _subject(title, _pages(db, key))
        db.execute('UPDATE study_book SET metadata=? WHERE id=?', (_seal_meta(key, meta), key))
        db.execute('UPDATE book SET updated=? WHERE id=?', (int(time.time()), key))
        return _books(db, key)[0]


def delete(key):
    with _database() as db:
        removed = db.execute('DELETE FROM book WHERE id=?', (_id(key),)).rowcount
        return {'deleted': bool(removed)}


def image(key, page):
    _require(type(page) is int and 1 <= page <= 4000)
    with _database() as db:
        value, = _one(db, 'SELECT data FROM study_image WHERE id=? AND n=?', (_id(key), page))
        return base64.b64decode(vault.unseal('image:' + key, page, value), validate=True)


def rate(payload):
    _require(isinstance(payload, dict) and set(payload) == {'id', 'rating'})
    event, rating = payload['id'], payload['rating']
    _require(type(event) is int and 0 < event < 2**63 and type(rating) is int and 1 <= rating <= 5)
    with _database() as db:
        if not db.execute("UPDATE study_event SET rating=? WHERE id=? AND task IN ('summary','extract')", (rating, event)).rowcount:
            raise KeyError('Summary not found.')
        return {'ok': True}


def quiz(payload):
    _require(isinstance(payload, dict) and set(payload) == {'id', 'correct', 'total'})
    correct, total = payload['correct'], payload['total']
    _require(type(correct) is int and type(total) is int and 0 <= correct <= total and 1 <= total <= 10000)
    with _database() as db:
        cursor = db.execute('''INSERT INTO study_event
            (book,revision,task,at,latency,outcome,words,source_words,correct,total,origin)
            SELECT id,revision,'score',?,0,'none',0,words,?,?,'desktop' FROM study_book WHERE id=?''',
            (int(time.time()), correct, total, _id(payload['id'])))
        if not cursor.rowcount:
            raise KeyError('Reading not found.')
        return {'ok': True}


def extract(payload):
    """Store a user-requested local extract separately from AI-generated summaries."""
    _require(isinstance(payload, dict) and {'id', 'text'} <= set(payload) <= {'id', 'text', 'revision'})
    text = payload['text']
    _require(isinstance(text, str) and len(text) <= 24000)
    turn = Turn(True)
    turn.read(payload['id'], 'extract', payload.get('revision'))
    _require(turn.save(text, {'topics': []}, 'none'))
    return {'ok': True}


def _books(db, key=None):
    sql = '''SELECT b.id,b.title,b.updated,s.source,s.metadata,s.words,s.revision,
        (SELECT count(*) FROM page p WHERE p.id=b.id),
        (SELECT count(*) FROM study_event e WHERE e.book=b.id AND e.task IN ('summary','extract')),
        (SELECT e.id FROM study_event e WHERE e.book=b.id AND e.task IN ('summary','extract') AND e.revision=s.revision
          ORDER BY e.id DESC LIMIT 1)
        FROM book b JOIN study_book s USING(id)'''
    books = []
    if key is not None:
        sql += ' WHERE b.id=?'
    for k, title, updated, source, value, words, revision, pages, count, latest in db.execute(
            sql + ' ORDER BY updated DESC,b.rowid DESC', (key,) if key is not None else ()):
        meta = _meta(k, value)
        excerpt = ''
        if latest:
            summary, = _one(db, 'SELECT summary FROM study_event WHERE id=?', (latest,))
            excerpt = vault.unseal('summary:' + k, latest, summary)[:240]
        books.append({'id': k, 'title': meta.get('alias') or vault.unseal(k, 0, title), 'source': source, 'updated': updated,
                      'subject': meta['subject'], 'tags': meta['tags'], 'words': words, 'pageCount': pages,
                      'images': [n for n, in db.execute('SELECT n FROM study_image WHERE id=? ORDER BY n', (k,))],
                      'summaryCount': count, 'latestSummary': excerpt, 'revision': revision})
    if key is not None and not books:
        raise KeyError('Reading not found.')
    return books


def _events(db, key=None):
    text_field = ',e.summary' if key is not None else ''
    sql = f'''SELECT e.id,e.book,e.task,e.at,e.latency,e.outcome,e.words,e.source_words,e.rating,
                    e.correct,e.total,e.origin,e.topic,e.revision=s.revision{text_field}
             FROM study_event e JOIN study_book s ON s.id=e.book'''
    params = (EVENT_LIMIT,)
    if key is not None:
        sql += " WHERE e.book=? AND e.task IN ('summary','extract')"
        params = (key, SUMMARY_LIMIT)
    events = []
    for row in db.execute(sql + ' ORDER BY e.id DESC LIMIT ?', params):
        event, k, task, at, latency, outcome, words, source_words, rating, correct, total, origin, topic, current = row[:14]
        result = {'id': event, 'book': k, 'task': task, 'at': at, 'latencyMs': latency, 'check': outcome,
                  'words': words, 'sourceWords': source_words, 'rating': rating, 'correct': correct, 'total': total,
                  'origin': origin, 'topic': vault.unseal('topic:' + k, event, topic) if topic else '',
                  'current': bool(current)}
        if key is not None:
            result['text'] = vault.unseal('summary:' + k, event, row[-1])
        events.append(result)
    return events


def overview():
    with _database() as db:
        db.execute('BEGIN')
        count, = db.execute('SELECT count(*) FROM study_event').fetchone()
        return {'books': _books(db), 'events': _events(db), 'eventCount': count}


def book(key):
    with _database() as db:
        db.execute('BEGIN')
        result = _books(db, _id(key))[0]
        return dict(result, pages=_pages(db, key), summaries=_events(db, key))


class Turn:
    """One request, its trusted origin and a snapshot of its reading's revision."""

    def __init__(self, desktop):
        self.desktop = desktop
        self.started = time.monotonic()
        self.revision = None

    def read(self, key, task, revision=None):
        self.revision = None
        if not key and not self.desktop:
            return []
        self.key, self.task = _id(key), task
        with _database() as db:
            db.execute('BEGIN')
            row = db.execute('SELECT source,revision FROM study_book WHERE id=?', (key,)).fetchone()
            if not row and not self.desktop:
                return []  # First USB sync may still be pending.
            _require(row and (self.desktop or row[0] == 'quest'))
            _require(revision is None or revision == row[1])
            self.revision = row[1]
            return _pages(db, key) if task != 'extract' else []

    def save(self, answer, plan, outcome):
        if not self.revision:
            return
        keep_text = self.task in ('summary', 'extract')
        if keep_text:
            answer = answer_review.visible(answer)
        latency = 0 if self.task == 'extract' else max(0, round((time.monotonic() - self.started) * 1000))
        with _database() as db:
            # One atomic revision check and insert. Deletion, replacement and
            # delete/recreate races must not attach an old answer to a new book.
            cursor = db.execute('''INSERT INTO study_event
                (book,revision,task,at,latency,outcome,words,source_words,origin)
                SELECT id,revision,?,?,?,?,?,words,? FROM study_book WHERE id=? AND revision=?''',
                (self.task, int(time.time()), latency, outcome, len(answer.split()),
                 'desktop' if self.desktop else 'quest', self.key, self.revision))
            if not cursor.rowcount:
                return
            event = cursor.lastrowid
            summary = vault.seal('summary:' + self.key, event, answer) if keep_text else None
            topic = vault.seal('topic:' + self.key, event, plan['topics'][0]) if plan['topics'] else None
            if summary or topic:
                db.execute('UPDATE study_event SET summary=?,topic=? WHERE id=?', (summary, topic, event))
        self.revision = None
        return True
