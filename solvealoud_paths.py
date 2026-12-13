"""Resolve SolveAloud settings without copying or renaming a user's Lumen data."""
import os
from pathlib import Path
import stat


def env(name, default=None):
    """An explicit new setting takes priority, including clearing an old override."""
    value = os.getenv("SOLVEALOUD_" + name)
    if value is None:
        value = os.getenv("LUMEN_" + name)
    return value or default


def _trusted_file(root, relative):
    """Never auto-select a redirected or shared legacy file for reading or writes."""
    path = root
    try:
        for part in ("", *Path(relative).parts):
            path = path / part
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return False
            if os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & 0o022):
                return False
        return stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    except OSError:
        return False


def data_home():
    """Keep a vault, its reports and dashboard history together in their original home."""
    override = env("HOME")
    if override:
        return Path(override).expanduser()
    current, old = Path.home() / "SolveAloud", Path.home() / "Lumen"
    # A fresh installer, model or diagnostic can create a folder before first
    # launch. Only actual user data counts. Never merge two existing archives.
    for group in (("readings.sqlite3",),
                  ("math-report.json", "stem/report.json", "stem/approval.json", "benchmark-history-v1.json")):
        if any((current / name).exists() for name in group):
            return current
        # A lower-priority report must not indirectly select a redirected vault.
        for name in group:
            candidate = old / name
            if candidate.exists() or candidate.is_symlink():
                return old if _trusted_file(old, name) else current
    return current


def install_home(existing=None):
    """Model and adapter locations are independent of the archive override."""
    current, old = Path.home() / "SolveAloud", Path.home() / "Lumen"
    if existing and not (current / existing).exists() and _trusted_file(old, existing):
        return old
    return current


def model_path(root, filename, selected=None):
    """Prefer complete files over partial downloads, then the new default."""
    if selected:
        path = Path(selected).expanduser()
        return path / filename if path.is_dir() else path
    relative = Path("models") / filename
    for suffix in ("", ".part"):
        existing = str(relative) + suffix
        for path in (root / filename, root / relative, install_home(existing) / relative):
            if suffix and (path.exists() or path.is_symlink()):
                continue
            if path.with_name(filename + suffix).is_file():
                return path
    return install_home() / relative


def training_cache(revision):
    """Reuse a pinned training cache without searching elsewhere for model files."""
    cache = Path.home() / ".cache"
    current = cache / "solvealoud-stem" / revision
    legacy = Path("lumen-stem") / revision
    if not (current / "config.json").exists() and _trusted_file(cache, legacy / "config.json"):
        return cache / legacy
    return current
