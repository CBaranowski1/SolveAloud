"""Fit the two-message SolveAloud prompt to the local Qwen context before generation."""
import http.client
import json

# System/user role markers, generation prefix, optional reasoning tags and margin.
_TEMPLATE = 256
_GAP = b'\n[excerpt shortened]\n'
_MAX_REPLY = 2 * 1024 * 1024


def _count(text, port, key):
    """Use only the paired loopback engine. HTTPConnection never follows redirects."""
    if not text:
        return 0
    body = json.dumps({'content': text, 'add_special': False, 'parse_special': False},
                      ensure_ascii=False).encode('utf-8')
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        conn.request('POST', '/tokenize', body,
                     {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
        with conn.getresponse() as reply:
            if reply.status != 200:
                raise ValueError('Tokenizer unavailable')
            raw = reply.read(_MAX_REPLY + 1)
            if len(raw) > _MAX_REPLY:
                raise ValueError('Tokenizer response too large')
            data = json.loads(raw)
    finally:
        conn.close()
    ids = data.get('tokens') if isinstance(data, dict) else None
    if (not isinstance(ids, list) or not 0 < len(ids) <= len(text.encode('utf-8'))
            or any(type(n) is not int or n < 0 for n in ids)):
        raise ValueError('Invalid tokenizer response')
    return len(ids)


def _clip(raw, size):
    """Trim UTF-8 at the cuts, keeping the source opening and the student's question."""
    if size >= len(raw):
        return raw.decode('utf-8')
    if size < 2 * len(_GAP) + 16:
        return raw[len(raw)-size:].decode('utf-8', 'ignore')
    room = size - len(_GAP)
    label = raw.rfind(b'Student request:')
    start = label
    if label >= 0:
        # The app puts a short level/style hint directly before the question.
        pref = raw.rfind(b'Teaching preference:', max(0, label - 512), label)
        if pref >= 0:
            start = pref
    if start < 0:
        tail = room // 2
    elif len(raw) - start <= room - min(start, room // 6):
        tail = max(room // 2, len(raw) - start)
    else:
        # Even the question is long. Protect the adjacent preference, the start
        # of the question, and its final conditions in addition to the source.
        head = min(start, room // 6)
        rest = room - head - len(_GAP)
        left = min(rest * 3 // 4, max(rest // 2, label - start + 48))
        return (raw[:head] + _GAP + raw[start:start+left] + _GAP +
                raw[-(rest-left):]).decode('utf-8', 'ignore')
    return (raw[:room-tail] + _GAP + raw[-tail:]).decode('utf-8', 'ignore')


def _allocate(messages, requested, capacity, count):
    system, user = messages
    room = capacity - count(system['content'])
    if room < 2:
        raise ValueError('Context is too small for the system message')
    text = user['content']
    tokens = count(text)
    # Leave a meaningful minimum for the question if the requested output
    # approaches the entire context. Ordinary questions keep their full cap.
    output = min(requested, room - min(tokens, 512, max(1, room // 3)))
    limit = room - output
    if tokens <= limit:
        return messages, output

    raw = text.encode('utf-8')
    # For the pinned byte-level tokenizer, one token per byte is a safe bound.
    best = _clip(raw, limit)
    if count is not _bytes:
        # Bounded interpolation adapts to different token densities in prose,
        # tables and equations. Only accept candidates that actually fit.
        lo, used, hi, over = 0, 0, len(raw), tokens
        for _ in range(6):
            if hi <= max(lo, limit) + 1:
                break
            estimate = lo + (hi - lo) * (limit - used) // (over - used)
            size = min(hi - 1, max(lo + 1, limit + 1, estimate))
            candidate = _clip(raw, size)
            n = count(candidate)
            if n <= limit:
                best, lo, used = candidate, size, n
                if limit - n <= 8:
                    break
            else:
                hi, over = size, n
    return [system, dict(user, content=best)], output


def _bytes(text):
    return len(text.encode('utf-8'))


def fit(messages, requested, port, key, window=16384):
    """Return a fitted system/user pair and a positive output cap. Never edit inputs."""
    if type(requested) is not int or requested < 1 or type(window) is not int:
        raise ValueError('Invalid token budget')
    capacity = window - _TEMPLATE
    if sum(_bytes(m['content']) for m in messages) + requested <= capacity:
        return messages, requested
    try:
        return _allocate(messages, requested, capacity, lambda text: _count(text, port, key))
    except (OSError, http.client.HTTPException, ValueError, RecursionError, OverflowError):
        # A server without /tokenize can still answer using the byte upper bound.
        return _allocate(messages, requested, capacity, _bytes)
