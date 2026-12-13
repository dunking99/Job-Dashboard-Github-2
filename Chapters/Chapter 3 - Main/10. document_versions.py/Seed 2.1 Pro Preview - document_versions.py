"""
=====================================================================
PIECE 3.10  -  CHAPTER 3: Tailoring
REQUIREMENT: Remember every version and spot stale ones.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python document_versions.py --demo     |     python document_versions.py --selftest
Depends on: nothing
=====================================================================
"""
from __future__ import annotations
import sqlite3, json, argparse, datetime, difflib, pathlib
from typing import Optional

DB_PATH = pathlib.Path(__file__).parent / "documents.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
    merged_id TEXT NOT NULL,
    kind TEXT NOT NULL,            -- 'cv', 'cover_letter', 'answers'
    version INTEGER NOT NULL,
    content TEXT NOT NULL,         -- JSON
    created_on TEXT NOT NULL,
    master_hash TEXT NOT NULL,
    job_hash TEXT NOT NULL,
    truth_ok INTEGER NOT NULL DEFAULT 0,
    approved INTEGER NOT NULL DEFAULT 0,
    approved_on TEXT,
    exported_path TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS idx_docs_key ON documents(merged_id, kind, version);
"""


# ---------- Connection helper ----------
def connect(path: str | pathlib.Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def _today() -> str:
    return datetime.date.today().isoformat()


# ---------- Functions ----------
def save_version(conn: sqlite3.Connection, merged_id: str, kind: str, content: dict,
                 master_hash: str, job_hash: str, truth_ok: bool,
                 note: str = "", exported_path: Optional[str] = None) -> int:
    """Insert a new version. Version number auto-increments per (merged_id, kind). Returns doc_id."""
    assert kind in ("cv", "cover_letter", "answers")
    cur = conn.execute(
        "SELECT COALESCE(MAX(version), 0) + 1 AS nv FROM documents WHERE merged_id = ? AND kind = ?",
        (merged_id, kind),
    )
    new_version = cur.fetchone()["nv"]
    cur = conn.execute(
        """INSERT INTO documents(merged_id, kind, version, content, created_on,
           master_hash, job_hash, truth_ok, approved, approved_on, exported_path, note)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?)""",
        (merged_id, kind, new_version, json.dumps(content), _today(),
         master_hash, job_hash, 1 if truth_ok else 0, exported_path, note),
    )
    conn.commit()
    return cur.lastrowid


def latest(conn: sqlite3.Connection, merged_id: str, kind: str) -> Optional[dict]:
    cur = conn.execute(
        "SELECT * FROM documents WHERE merged_id = ? AND kind = ? ORDER BY version DESC LIMIT 1",
        (merged_id, kind),
    )
    row = cur.fetchone()
    return _row_to_dict(row) if row else None


def history(conn: sqlite3.Connection, merged_id: str, kind: str) -> list[dict]:
    cur = conn.execute(
        "SELECT * FROM documents WHERE merged_id = ? AND kind = ? ORDER BY version ASC",
        (merged_id, kind),
    )
    return [_row_to_dict(r) for r in cur.fetchall()]


def get(conn: sqlite3.Connection, doc_id: int) -> Optional[dict]:
    cur = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,))
    row = cur.fetchone()
    return _row_to_dict(row) if row else None


def approve(conn: sqlite3.Connection, doc_id: int) -> None:
    """Mark approved. Refuses if truth_ok is 0 (falsy)."""
    row = get(conn, doc_id)
    if not row:
        raise ValueError(f"No document with doc_id={doc_id}")
    if not row["truth_ok"]:
        raise RuntimeError(f"Cannot approve doc_id={doc_id}: truth_ok is false. Fix violations first.")
    conn.execute("UPDATE documents SET approved = 1, approved_on = ? WHERE doc_id = ?",
                 (_today(), doc_id))
    conn.commit()


def is_stale(conn: sqlite3.Connection, doc_id: int,
             current_master_hash: str, current_job_hash: str) -> tuple[bool, str]:
    row = get(conn, doc_id)
    if not row:
        return True, "document not found"
    reasons = []
    if row["master_hash"] != current_master_hash:
        reasons.append("master profile changed")
    if row["job_hash"] != current_job_hash:
        reasons.append("job description changed")
    if reasons:
        return True, "; ".join(reasons)
    return False, ""


def mark_exported(conn: sqlite3.Connection, doc_id: int, path: str) -> None:
    conn.execute("UPDATE documents SET exported_path = ? WHERE doc_id = ?", (str(path), doc_id))
    conn.commit()


def diff_text(old: str, new: str) -> str:
    """Return a readable unified-diff-like line diff."""
    old_lines = (old or "").splitlines()
    new_lines = (new or "").splitlines()
    diff = difflib.unified_diff(old_lines, new_lines, fromfile="old", tofile="new", lineterm="")
    return "\n".join(diff)


# ---------- Internal helpers ----------
def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["content"] = json.loads(d["content"]) if d["content"] else {}
    except json.JSONDecodeError:
        d["content"] = {}
    d["truth_ok"] = bool(d["truth_ok"])
    d["approved"] = bool(d["approved"])
    return d


# ---------- Demo / Selftest ----------
def run_demo():
    import tempfile
    tmp = pathlib.Path(tempfile.mkdtemp())
    db = tmp / "documents_demo.sqlite"
    conn = connect(db)
    # Save a first version
    content_v1 = {"label": "DRAFT", "paragraphs": [{"text": "Hello v1"}]}
    id1 = save_version(conn, "job_abc", "cv", content_v1,
                       master_hash="hashM1", job_hash="hashJ1", truth_ok=True,
                       note="first draft")
    print(f"[demo] saved doc_id={id1} (version 1)")
    # Save a second version with different content
    content_v2 = {"label": "DRAFT", "paragraphs": [{"text": "Hello v2"}]}
    id2 = save_version(conn, "job_abc", "cv", content_v2,
                       master_hash="hashM1", job_hash="hashJ1", truth_ok=True,
                       note="tweaked bullet")
    print(f"[demo] saved doc_id={id2} (version 2)")
    # Latest is v2
    lat = latest(conn, "job_abc", "cv")
    print(f"[demo] latest version: {lat['version']}")
    # Approve v2
    approve(conn, id2)
    # Staleness check
    stale, reason = is_stale(conn, id2, "hashM1", "hashJ1")
    print(f"[demo] is_stale with same hashes: {stale}")
    stale2, reason2 = is_stale(conn, id2, "hashM_NEW", "hashJ1")
    print(f"[demo] is_stale after master edit: {stale2} ({reason2})")
    # A doc that fails truth check cannot be approved
    id3 = save_version(conn, "job_abc", "cv", {"label": "DRAFT"},
                       master_hash="hashM1", job_hash="hashJ1", truth_ok=False,
                       note="bad version")
    try:
        approve(conn, id3)
        print("[demo] ERROR: should have refused approval")
    except RuntimeError as e:
        print(f"[demo] correctly refused approval for untruthful version: {e}")
    # Diff
    old_txt = "Hello v1\nSecond line\n"
    new_txt = "Hello v2\nSecond line\nThird line\n"
    print("\n[demo] diff:")
    print(diff_text(old_txt, new_txt))
    conn.close()
    print("[demo] ok")


def run_selftest():
    import tempfile
    tmp = pathlib.Path(tempfile.mkdtemp())
    db = tmp / "test.sqlite"
    conn = connect(db)

    # 1. First save gives version 1
    id1 = save_version(conn, "j1", "cv", {"text": "v1"}, "m1", "j1", truth_ok=True)
    assert id1 > 0
    assert get(conn, id1)["version"] == 1

    # 2. Second save for same merged_id + kind -> version 2
    id2 = save_version(conn, "j1", "cv", {"text": "v2"}, "m1", "j1", truth_ok=True)
    assert get(conn, id2)["version"] == 2

    # 3. Latest is the highest version
    lat = latest(conn, "j1", "cv")
    assert lat["doc_id"] == id2 and lat["version"] == 2

    # 4. History returns all in order
    hist = history(conn, "j1", "cv")
    assert [h["version"] for h in hist] == [1, 2]

    # 5. Approval blocked when truth_ok=0
    id_bad = save_version(conn, "j1", "cv", {"text": "bad"}, "m1", "j1", truth_ok=False)
    try:
        approve(conn, id_bad)
        assert False, "expected refusal"
    except RuntimeError:
        pass

    # 6. Approval succeeds when truth_ok=1
    approve(conn, id2)
    assert get(conn, id2)["approved"] is True
    assert get(conn, id2)["approved_on"]  # a date string

    # 7. Staleness: master hash change
    stale, reason = is_stale(conn, id2, "mNEW", "j1")
    assert stale and "master" in reason
    # 8. Staleness: job hash change
    stale2, reason2 = is_stale(conn, id2, "m1", "jNEW")
    assert stale2 and "job" in reason2
    # 9. No staleness when both match
    stale3, reason3 = is_stale(conn, id2, "m1", "j1")
    assert not stale3

    # 10. diff_text output
    d = diff_text("line1\nline2\n", "line1\nline2 changed\nline3\n")
    assert "line2 changed" in d
    assert "+line3" in d.replace("+", "+") or "line3" in d

    # 11. mark_exported sets path
    mark_exported(conn, id2, "/tmp/out.docx")
    assert get(conn, id2)["exported_path"] == "/tmp/out.docx"

    # 12. cover_letter kind works
    id_l = save_version(conn, "j1", "cover_letter", {"text": "letter"}, "m1", "j1", truth_ok=True)
    assert get(conn, id_l)["kind"] == "cover_letter"

    conn.close()
    print("SELFTEST PASSED")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.demo:
        run_demo()
    elif a.selftest:
        run_selftest()
    else:
        print("Use --demo or --selftest.")


if __name__ == "__main__":
    main()
