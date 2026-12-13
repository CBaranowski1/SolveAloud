"""Local reading storage. Windows binds titles and page text to the user's DPAPI profile.

Opening a legacy Windows archive migrates live rows in one transaction. It cannot
erase plaintext from older backups, historical journal copies or disk snapshots.
Reading IDs, timestamps, page numbers, lengths and the headset copy stay outside
this protection. Other processes running under the same account may decrypt data.
On POSIX the private SQLite file is plaintext. Protected archives never downgrade.
"""
import ctypes
import functools
import os
import sqlite3
import stat

_WINDOWS = os.name == 'nt'
# Persistent format and DPAPI entropy from the original release. Renaming
# these values or the lumen_vault table would lock users out of existing data.
_TAG = b'Lumen/DPAPI/v1\0'
_OWNER = 'Lumen reading archive v1'


class VaultError(OSError):
    """A protected archive is unavailable or does not belong to this profile."""


def private_file(path):
    """Create a private POSIX file before SQLite opens it, even under a loose umask."""
    if os.name == 'nt':
        return
    directory = path.parent.stat()
    if directory.st_uid != os.getuid() or directory.st_mode & 0o022:
        raise VaultError('Select a private archive directory owned by your account.')
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            raise VaultError('Select a private, regular archive file.')
        if stat.S_IMODE(info.st_mode) != 0o600:
            os.fchmod(fd, 0o600)
    finally:
        os.close(fd)


class _Blob(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('data', ctypes.c_void_p)]


@functools.lru_cache(maxsize=1)
def _api():
    # LOAD_LIBRARY_SEARCH_SYSTEM32. Never search beside the launcher for these DLLs.
    crypt = ctypes.WinDLL('crypt32.dll', winmode=0x800, use_last_error=True)
    kernel = ctypes.WinDLL('kernel32.dll', winmode=0x800, use_last_error=True)
    blob = ctypes.POINTER(_Blob)
    for fn in (crypt.CryptProtectData, crypt.CryptUnprotectData):
        fn.argtypes = [blob, ctypes.c_void_p, blob, ctypes.c_void_p,
                       ctypes.c_void_p, ctypes.c_uint32, blob]
        fn.restype = ctypes.c_int
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    return crypt, kernel


def _dpapi(raw, context, decrypt):
    """User scope, no interaction. Additional entropy binds a value to its row."""
    crypt, kernel = _api()
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    source = ctypes.create_string_buffer(raw)
    scope = ctypes.create_string_buffer(context)
    incoming = _Blob(len(raw), ctypes.addressof(source))
    entropy = _Blob(len(context), ctypes.addressof(scope))
    result = _Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN only. Never use CRYPTPROTECT_LOCAL_MACHINE.
        ok = fn(ctypes.byref(incoming), None, ctypes.byref(entropy), None, None,
                1, ctypes.byref(result))
        if not ok or not result.size or not result.data:
            raise VaultError('Cannot access the archive under this Windows profile.')
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.memset(source, 0, len(raw))
        if result.data:
            ctypes.memset(result.data, 0, result.size)
            kernel.LocalFree(result.data)


def _context(key, page):
    return _TAG + str(page).encode('ascii') + b':' + key.encode('utf-8')


def seal(key, page, value):
    if not isinstance(value, str):
        raise VaultError('Unexpected archive field type.')
    if not _WINDOWS:
        return value
    raw = _TAG + value.encode('utf-8')
    return _TAG + _dpapi(raw, _context(key, page), False)


def unseal(key, page, value):
    if not _WINDOWS and isinstance(value, str):
        return value
    if not _WINDOWS or not isinstance(value, bytes) or not value.startswith(_TAG):
        raise VaultError('Unsupported or damaged reading archive.')
    raw = _dpapi(value[len(_TAG):], _context(key, page), True)
    if not raw.startswith(_TAG):
        raise VaultError('Reading archive integrity check failed.')
    try:
        return raw[len(_TAG):].decode('utf-8')
    except UnicodeDecodeError:
        raise VaultError('Reading archive contains an unreadable entry.') from None


def prepare(db):
    """Check the profile before allowing any operation, including overwrite/delete."""
    db.execute('CREATE TABLE IF NOT EXISTS lumen_vault(singleton INTEGER PRIMARY KEY CHECK(singleton=1), owner BLOB NOT NULL)')

    def checked():
        row = db.execute('SELECT owner FROM lumen_vault WHERE singleton=1').fetchone()
        if not row:
            return False
        if not _WINDOWS or unseal('', -1, row[0]) != _OWNER:
            raise VaultError('This archive requires the original Windows profile.')
        return True

    if checked():
        return
    if not _WINDOWS:
        return
    # Recheck after taking the writer lock in case another request migrated first.
    with db:
        db.execute('BEGIN IMMEDIATE')
        if checked():
            return
        owner = seal('', -1, _OWNER)
        if unseal('', -1, owner) != _OWNER:
            raise VaultError('Reading archive protection unavailable.')
        # Stream SQLite rows through the protection function. Fail and roll back
        # the entire migration on unreadable data, including any unknown BLOB.
        db.create_function('lumen_protect', 3, seal)
        try:
            db.execute('UPDATE book SET title=lumen_protect(id,0,title)')
            db.execute('UPDATE page SET body=lumen_protect(id,n,body)')
        except sqlite3.Error as exc:
            raise VaultError('Could not protect legacy readings. Migration rolled back.') from exc
        finally:
            db.create_function('lumen_protect', 3, None)
        # An older launcher cannot accidentally write cleartext into a migrated archive.
        for table, column in (('book', 'title'), ('page', 'body')):
            for action in ('INSERT', 'UPDATE'):
                db.execute(f"""CREATE TRIGGER protect_{table}_{action} BEFORE {action} ON {table}
                               WHEN typeof(NEW.{column}) <> 'blob'
                               BEGIN SELECT RAISE(ABORT,'Protected fields require the current SolveAloud version'); END""")
        db.execute('INSERT INTO lumen_vault VALUES(1,?)', (owner,))
