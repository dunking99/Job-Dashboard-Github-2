"""Shared by the dashboard servers (everything in finders/).

Goal: after any change, a plain browser refresh shows it.
- Data: a server re-reads its job list when its database file has been written to
  (db_changed / mark_db).
- Code: a server restarts itself, with the same command and port, when a Python file it has
  loaded changes, as long as it is not busy with an update (watch). A file with a syntax error
  does not restart the server until it is fixed. The page reloads itself when the server returns.
Static files (html, css, js) are read from disk on every request, so they need nothing.
"""
import os
import sys
import threading
import time
from pathlib import Path

SHARED = Path(__file__).resolve().parent     # the site-scraping-scripts folder
_db_seen = {}


def _db_stamp(db_path):
    """Changes whenever the sqlite file, or its write-ahead log, is written."""
    db = Path(db_path)
    return tuple(p.stat().st_mtime if p.exists() else 0 for p in (db, Path(str(db) + "-wal")))


def mark_db(*db_paths):
    """Record the database state. Call it just before reading, so a write during the read is seen next time."""
    for p in db_paths:
        _db_seen[str(p)] = _db_stamp(p)


def db_changed(*db_paths):
    return any(_db_stamp(p) != _db_seen.get(str(p)) for p in db_paths)


def _loaded_project_files():
    """The project's Python files this process has loaded: its own server file and the shared modules."""
    files = set()
    for mod in list(sys.modules.values()):
        name = getattr(mod, "__file__", None)
        if isinstance(name, str) and name.endswith(".py"):
            path = Path(name).resolve()
            if SHARED in path.parents:
                files.add(path)
    return files


def _stamps(files):
    out = {}
    for f in files:
        try:
            out[f] = f.stat().st_mtime
        except OSError:
            out[f] = None
    return out


def _compiles(path):
    try:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
        return True
    except (SyntaxError, OSError, UnicodeDecodeError) as e:
        print(f"Not restarting yet: {path.name} has an error ({type(e).__name__}: {e})", flush=True)
        return False


def watch(busy=lambda: False, interval=1.0, extra=()):
    """Start a background check that restarts this process when a loaded project file changes.
    busy() returns True while an update is running; the restart waits until it is False."""
    files = _loaded_project_files() | {Path(p).resolve() for p in extra}
    seen = _stamps(files)

    def loop():
        nonlocal seen
        while True:
            time.sleep(interval)
            now = _stamps(files)
            if now == seen or busy():
                continue
            changed = [f for f in files if now.get(f) != seen.get(f)]
            seen = now
            if all(_compiles(f) for f in changed if f.exists()):
                print("Code changed: restarting this server", flush=True)
                os.execv(sys.executable, [sys.executable] + sys.argv)

    threading.Thread(target=loop, daemon=True, name="code-watch").start()
