"""
=====================================================================
PIECE 3.10  -  CHAPTER 3: TAILORING
REQUIREMENT: keep every version of a document and say when one is out of date
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python document_versions.py --demo     |     python document_versions.py --selftest
Depends on: nothing
Reads:      documents.sqlite (this piece's own file)      Writes: documents.sqlite
=====================================================================
The merged job list and my master profile are never written by this piece.
It only writes to its own documents.sqlite.
"""

import difflib
import json
import sqlite3
import sys
import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "documents.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
  doc_id INTEGER PRIMARY KEY,
  merged_id TEXT,
  kind TEXT,
  version INTEGER,
  content TEXT,
  created_on TEXT,
  master_hash TEXT,
  job_hash TEXT,
  truth_ok INTEGER,
  approved INTEGER,
  approved_on TEXT,
  exported_path TEXT,
  note TEXT
)
"""

KINDS = ("cv", "cover_letter", "answers")


def connect(path=DB_PATH):
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def _row_to_dict(row):
    if row is None:
        return None
    d = dict(row)
    try:
        d["content"] = json.loads(d.get("content") or "null")
    except ValueError:
        pass          # leave the raw text rather than lose it
    return d


# ---------------------------------------------------------------------------
# Saving and reading versions
# ---------------------------------------------------------------------------
def save_version(conn, merged_id, kind, content, master_hash, job_hash,
                 truth_ok, note="", created_on=None):
    """Store a new version. The version number is the previous one plus 1,
    counted separately for each merged_id and kind."""
    if kind not in KINDS:
        raise ValueError("kind must be one of %s, got %r" % (", ".join(KINDS), kind))
    prev = conn.execute("SELECT MAX(version) AS v FROM documents WHERE merged_id = ? AND kind = ?",
                        (merged_id, kind)).fetchone()["v"] or 0
    version = int(prev) + 1
    cur = conn.execute(
        "INSERT INTO documents(merged_id, kind, version, content, created_on, master_hash, "
        "job_hash, truth_ok, approved, approved_on, exported_path, note) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (merged_id, kind, version, json.dumps(content, ensure_ascii=False),
         created_on or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
         master_hash, job_hash, 1 if truth_ok else 0, 0, "", "", note or ""))
    conn.commit()
    return cur.lastrowid, version


def get(conn, doc_id):
    row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
    return _row_to_dict(row)


def latest(conn, merged_id, kind):
    row = conn.execute("SELECT * FROM documents WHERE merged_id = ? AND kind = ? "
                       "ORDER BY version DESC LIMIT 1", (merged_id, kind)).fetchone()
    return _row_to_dict(row)


def history(conn, merged_id, kind=None):
    """All versions, newest first."""
    if kind:
        rows = conn.execute("SELECT * FROM documents WHERE merged_id = ? AND kind = ? "
                            "ORDER BY version DESC", (merged_id, kind)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM documents WHERE merged_id = ? ORDER BY kind, version DESC",
                            (merged_id,)).fetchall()
    return [_row_to_dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Approving
# ---------------------------------------------------------------------------
def approve(conn, doc_id):
    """Mark a version approved. Refuses while the truth check has not passed."""
    doc = get(conn, doc_id)
    if not doc:
        return False, "no document with doc_id %s" % doc_id
    if not doc["truth_ok"]:
        return False, ("refused: this version failed the truth check, so it cannot be approved. "
                       "Fix the violations and save a new version first.")
    conn.execute("UPDATE documents SET approved = 1, approved_on = ? WHERE doc_id = ?",
                 (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), doc_id))
    conn.commit()
    return True, "approved version %d (%s)" % (doc["version"], doc["kind"])


def unapprove(conn, doc_id):
    conn.execute("UPDATE documents SET approved = 0, approved_on = '' WHERE doc_id = ?", (doc_id,))
    conn.commit()
    return True, "approval removed"


# ---------------------------------------------------------------------------
# Staleness and comparison
# ---------------------------------------------------------------------------
def is_stale(conn, doc_id, current_master_hash, current_job_hash):
    """A version is stale if my profile or the job text changed since it was made."""
    doc = get(conn, doc_id)
    if not doc:
        return True, "no document with doc_id %s" % doc_id
    reasons = []
    if str(doc.get("master_hash", "")) != str(current_master_hash):
        reasons.append("your master profile has changed since this version was made")
    if str(doc.get("job_hash", "")) != str(current_job_hash):
        reasons.append("the job text has changed since this version was made")
    return (bool(reasons), "; ".join(reasons))


def diff_text(old, new):
    """A readable line-by-line difference, prefixed with - and +."""
    old_lines = str(old or "").splitlines()
    new_lines = str(new or "").splitlines()
    out = list(difflib.unified_diff(old_lines, new_lines, fromfile="old", tofile="new", lineterm=""))
    return "\n".join(out) if out else "no differences"


def mark_exported(conn, doc_id, path):
    conn.execute("UPDATE documents SET exported_path = ? WHERE doc_id = ?", (str(path), doc_id))
    conn.commit()
    return str(path)


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------
def demo():
    demo_db = HERE / "documents_demo.sqlite"
    if demo_db.exists():
        demo_db.unlink()
    conn = connect(demo_db)
    print("PIECE 3.10 - demo, using %s\n" % demo_db.name)

    merged_id = "merged_demo_0001"
    cv_v1 = {"label": "DRAFT", "sections": [{"heading": "Education", "entries": []}], "bullets": ["Drafted briefs."]}
    doc_id, version = save_version(conn, merged_id, "cv", cv_v1, master_hash="aaaa1111",
                                   job_hash="jjjj1111", truth_ok=1, note="first draft")
    print("saved version %d (doc_id %d)" % (version, doc_id))
    cv_v2 = {"label": "DRAFT", "sections": [{"heading": "Education", "entries": []}],
             "bullets": ["Drafted 3 policy briefs on housing."]}
    doc_id2, version2 = save_version(conn, merged_id, "cv", cv_v2, master_hash="aaaa1111",
                                     job_hash="jjjj1111", truth_ok=1, note="after your edits")
    print("saved version %d (doc_id %d)" % (version2, doc_id2))
    doc_id3, version3 = save_version(conn, merged_id, "cover_letter", {"paragraphs": []},
                                     master_hash="aaaa1111", job_hash="jjjj1111", truth_ok=0,
                                     note="truth check failed")
    print("saved a cover letter as version %d with truth_ok=0 (doc_id %d)" % (version3, doc_id3))

    print("\nlatest CV: version %s, %s" % (latest(conn, merged_id, "cv")["version"],
                                           latest(conn, merged_id, "cv")["note"]))
    print("history for this job: %s" % [(d["kind"], d["version"], d["truth_ok"])
                                        for d in history(conn, merged_id)])

    print("\ntrying to approve the cover letter that failed the truth check:")
    print("  %s" % approve(conn, doc_id3)[1])
    print("approving the CV version %d:" % version2)
    print("  %s" % approve(conn, doc_id2)[1])

    print("\nstaleness checks on version %d:" % version2)
    print("  unchanged hashes -> %s" % (is_stale(conn, doc_id2, "aaaa1111", "jjjj1111"),))
    print("  profile changed  -> %s" % (is_stale(conn, doc_id2, "bbbb2222", "jjjj1111"),))
    print("  job text changed -> %s" % (is_stale(conn, doc_id2, "aaaa1111", "kkkk2222"),))

    print("\nmarking it exported and reading the path back:")
    mark_exported(conn, doc_id2, "out/2026-03-01_Example_Bank_Graduate_Analyst_CV.docx")
    print("  exported_path = %s" % get(conn, doc_id2)["exported_path"])

    print("\ndiff between version 1 and version 2:")
    print(diff_text(json.dumps(cv_v1["bullets"]), json.dumps(cv_v2["bullets"])))
    conn.close()


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest():
    tmp = HERE / "_p310_tmp.sqlite"
    if tmp.exists():
        tmp.unlink()
    conn = connect(tmp)
    mid = "merged_test_0001"

    # 1 versions count up from 1 per merged_id and kind
    i1, v1 = save_version(conn, mid, "cv", {"a": 1}, "m1", "j1", truth_ok=1)
    i2, v2 = save_version(conn, mid, "cv", {"a": 2}, "m1", "j1", truth_ok=1)
    assert (v1, v2) == (1, 2), "check 1: %s" % ((v1, v2),)
    # 2 each merged_id and kind counts separately
    i3, v3 = save_version(conn, mid, "cover_letter", {"p": 1}, "m1", "j1", truth_ok=0)
    i4, v4 = save_version(conn, "merged_test_0002", "cv", {"a": 9}, "m1", "j1", truth_ok=1)
    assert v3 == 1 and v4 == 1, "check 2: %s %s" % (v3, v4)
    # 3 a kind that is not allowed is refused
    try:
        save_version(conn, mid, "diary", {}, "m1", "j1", truth_ok=1)
        raise AssertionError("check 3: a bad kind was accepted")
    except ValueError:
        pass
    # 4 latest gives the newest version
    assert latest(conn, mid, "cv")["doc_id"] == i2, "check 4"
    assert latest(conn, mid, "cv")["content"] == {"a": 2}, "check 4b: content did not come back as JSON"
    # 5 history is newest first
    h = history(conn, mid, "cv")
    assert [d["version"] for d in h] == [2, 1], "check 5: %s" % [d["version"] for d in h]
    # 6 approval is refused while the truth check has not passed
    ok, why = approve(conn, i3)
    assert ok is False and "refused" in why, "check 6: %s" % why
    assert get(conn, i3)["approved"] == 0, "check 6b"
    # 7 approval works once the truth check has passed
    ok, why = approve(conn, i2)
    assert ok is True, "check 7: %s" % why
    assert get(conn, i2)["approved"] == 1 and get(conn, i2)["approved_on"], "check 7b"
    # 8 stale when the master profile changes
    stale, reason = is_stale(conn, i2, "m1", "j1")
    assert stale is False, "check 8a: %s" % reason
    stale, reason = is_stale(conn, i2, "CHANGED", "j1")
    assert stale is True and "profile" in reason, "check 8b: %s" % reason
    # 9 stale when the job text changes
    stale, reason = is_stale(conn, i2, "m1", "CHANGED")
    assert stale is True and "job" in reason, "check 9: %s" % reason
    # 10 an unknown doc_id counts as stale, never silently fine
    stale, reason = is_stale(conn, 9999, "m1", "j1")
    assert stale is True, "check 10"
    # 11 mark_exported stores the path
    mark_exported(conn, i2, "out/cv.docx")
    assert get(conn, i2)["exported_path"] == "out/cv.docx", "check 11"
    # 12 diff shows the changed lines and says when there are none
    d = diff_text("line one\nline two", "line one\nline three")
    assert "-line two" in d and "+line three" in d, "check 12: %s" % d
    assert diff_text("same", "same") == "no differences", "check 12b"
    # 13 a separate merged_id keeps its own history
    assert [d["version"] for d in history(conn, "merged_test_0002", "cv")] == [1], "check 13"
    # 14 the truth_ok flag is stored as 0 or 1
    assert get(conn, i3)["truth_ok"] == 0 and get(conn, i2)["truth_ok"] == 1, "check 14"
    conn.close()
    tmp.unlink(missing_ok=True)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print(__doc__)
        print("Use --demo or --selftest. This piece has no page.")
