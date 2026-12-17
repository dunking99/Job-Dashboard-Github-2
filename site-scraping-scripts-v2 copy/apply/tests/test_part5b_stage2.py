import os
import sqlite3
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import apply  # noqa: E402
import desk  # noqa: E402
import cover_letter  # noqa: E402
from fillers import engine  # noqa: E402


def setup_stage2_dbs(tmp_path):
    app_db = tmp_path / "apply_stage2.sqlite"
    dsk_db = tmp_path / "desk_stage2.sqlite"

    c_app = sqlite3.connect(app_db)
    c_app.executescript("""
        CREATE TABLE jobs(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, platform TEXT, form_url TEXT, title TEXT,
            company TEXT, score INTEGER, band TEXT, deadline TEXT, state TEXT, read_at TEXT);
        CREATE TABLE questions(key TEXT, pos INTEGER, field TEXT, label TEXT, kind TEXT, required INTEGER,
            options TEXT, word_limit INTEGER, PRIMARY KEY(key, field));
        CREATE TABLE answers(scope TEXT, qtext TEXT, answer TEXT, saved_at TEXT, PRIMARY KEY(scope, qtext));
        CREATE TABLE fact_links(qtext TEXT PRIMARY KEY, fact_key TEXT, label TEXT, saved_at TEXT);
        CREATE TABLE fills(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, run_at TEXT, page INTEGER,
            field TEXT, question TEXT, value TEXT, source TEXT, required INTEGER, why_blank TEXT);
        CREATE TABLE fill_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, run_at TEXT, status TEXT,
            reason TEXT, page INTEGER, cv_file TEXT, cv_pages INTEGER, letter_action TEXT, filled_count INTEGER, left_count INTEGER, screenshot TEXT);
    """)
    c_app.commit()
    c_app.close()

    c_desk = sqlite3.connect(dsk_db)
    c_desk.executescript("""
        CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT);
        CREATE TABLE drafts(key TEXT, kind TEXT, qtext TEXT, text TEXT, source TEXT, updated_at TEXT,
            label TEXT, file TEXT, PRIMARY KEY(key, kind, qtext));
        CREATE TABLE queue(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, title TEXT, company TEXT, location TEXT,
            score INTEGER, band TEXT, confidence TEXT, reasons TEXT, job_url TEXT, apply_url TEXT, deadline TEXT,
            deadline_raw TEXT, platform TEXT, form_url TEXT);
        CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE events(at TEXT, key TEXT, what TEXT);
    """)
    c_desk.commit()
    c_desk.close()

    return str(app_db), str(dsk_db)


# ==============================================================================
# 1. Queue saved in desk.sqlite, surviving Desk restarts
# ==============================================================================
def test_queue_saved_in_desk_sqlite_and_survives_restart(tmp_path):
    app_db, dsk_db = setup_stage2_dbs(tmp_path)
    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)):
        desk.init_auto_fill_queue()

        # Enqueue 2 jobs
        qid1 = desk.enqueue_auto_fill("siteA:job1", watch=True, include_cover=True)
        qid2 = desk.enqueue_auto_fill("siteA:job2", watch=False, include_cover=False)
        assert qid1 and qid2

        # Simulate job1 was in progress ('running') when Desk crashed / restarted
        c = sqlite3.connect(dsk_db)
        c.execute("UPDATE auto_fill_queue SET status='running', started_at='2026-12-10 10:00:00' WHERE id=?", (qid1,))
        c.commit()
        c.close()

        # Restart Desk
        desk.init_auto_fill_queue()

        c = sqlite3.connect(dsk_db)
        r1 = c.execute("SELECT status, reason FROM auto_fill_queue WHERE id=?", (qid1,)).fetchone()
        r2 = c.execute("SELECT status, reason FROM auto_fill_queue WHERE id=?", (qid2,)).fetchone()
        c.close()

        assert r1[0] == "needs_attention"
        assert "restarted" in r1[1].lower() or "attention" in r1[1].lower()
        assert r2[0] == "pending"


# ==============================================================================
# 2. Multi-job queue with error isolation
# ==============================================================================
def test_multi_job_queue_error_isolation(tmp_path):
    app_db, dsk_db = setup_stage2_dbs(tmp_path)
    c_app = sqlite3.connect(app_db)
    c_app.execute("INSERT INTO jobs VALUES('siteA:bad_job', 'siteA', 'bad_job', 'Greenhouse', 'http://gh/bad', 'Role', 'Co', 9, 'top', '2026-12-31', 'read', 'now')")
    c_app.execute("INSERT INTO jobs VALUES('siteA:good_job', 'siteA', 'good_job', 'Greenhouse', 'http://gh/good', 'Role', 'Co', 9, 'top', '2026-12-31', 'read', 'now')")
    c_app.commit()
    c_app.close()

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)):
        desk.init_auto_fill_queue()
        qid1 = desk.enqueue_auto_fill("siteA:bad_job")
        qid2 = desk.enqueue_auto_fill("siteA:good_job")

        def fake_fill(key, watch=True, include_cover=True):
            if "bad" in key:
                raise RuntimeError("Simulated network crash during fill")
            return engine.FillResult({"status": "ready_to_submit", "reason": "All good", "page": 1, "filled": [], "left": [], "stats": {}, "screenshot": "", "cv": "", "letter": "", "run_at": ""})

        with patch.object(desk, "_run_fill_job", side_effect=fake_fill):
            # Process job 1 (crashes with exception)
            desk.process_next_queue_item()
            # Process job 2 (succeeds)
            desk.process_next_queue_item()

        c = sqlite3.connect(dsk_db)
        r1 = c.execute("SELECT status, result_status, reason FROM auto_fill_queue WHERE id=?", (qid1,)).fetchone()
        r2 = c.execute("SELECT status, result_status, reason FROM auto_fill_queue WHERE id=?", (qid2,)).fetchone()
        c.close()

        assert r1[0] == "error"
        assert "Simulated network crash" in r1[2]
        assert r2[0] == "done"
        assert r2[1] == "ready_to_submit"


# ==============================================================================
# 3. Unread Greenhouse read first
# ==============================================================================
def test_unread_greenhouse_read_first(tmp_path):
    app_db, dsk_db = setup_stage2_dbs(tmp_path)
    c_app = sqlite3.connect(app_db)
    # siteA:first is Workday (already known)
    c_app.execute("INSERT INTO jobs VALUES('siteA:first', 'siteA', 'first', 'Workday', 'http://wd', 'Role 1', 'Co1', 9, 'top', '2026-12-31', 'read', 'now')")
    # siteB:gh is unread Greenhouse (state='browser')
    c_app.execute("INSERT INTO jobs VALUES('siteB:gh', 'siteB', 'gh', 'Greenhouse', 'http://gh', 'Role 2', 'Co2', 9, 'top', '2026-12-31', 'browser', 'now')")
    c_app.commit()
    c_app.close()

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)):
        desk.init_auto_fill_queue()
        qid1 = desk.enqueue_auto_fill("siteA:first")
        qid2 = desk.enqueue_auto_fill("siteB:gh")

        c = sqlite3.connect(dsk_db)
        next_item = desk.get_next_queued_item(c)
        c.close()

        # Even though siteA:first was queued first, siteB:gh (unread Greenhouse) is picked first!
        assert next_item[0] == qid2
        assert next_item[1] == "siteB:gh"


# ==============================================================================
# 4. No filler opens link
# ==============================================================================
def test_no_filler_opens_link(tmp_path):
    app_db, dsk_db = setup_stage2_dbs(tmp_path)
    c_app = sqlite3.connect(app_db)
    c_app.execute("INSERT INTO jobs VALUES('siteX:unsupported', 'siteX', 'unsupported', 'UnknownATS', 'http://custom-job.com/apply', 'Role X', 'CoX', 9, 'top', '2026-12-31', 'read', 'now')")
    c_app.commit()
    c_app.close()

    opened_urls = []
    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "open_in_chrome", side_effect=lambda url: opened_urls.append(url)):
        desk.init_auto_fill_queue()
        qid = desk.enqueue_auto_fill("siteX:unsupported")
        desk.process_next_queue_item()

    assert opened_urls == ["http://custom-job.com/apply"]
    c = sqlite3.connect(dsk_db)
    r = c.execute("SELECT status, result_status, reason FROM auto_fill_queue WHERE id=?", (qid,)).fetchone()
    c.close()
    assert r[0] == "done"
    assert r[1] == "manual"


# ==============================================================================
# 5. Closed jobs archive
# ==============================================================================
def test_closed_jobs_archive(tmp_path):
    app_db, dsk_db = setup_stage2_dbs(tmp_path)
    c_app = sqlite3.connect(app_db)
    c_app.execute("INSERT INTO jobs VALUES('siteY:closed_job', 'siteY', 'closed_job', 'Greenhouse', 'http://gh/closed', 'Role Y', 'CoY', 9, 'top', '2026-12-31', 'read', 'now')")
    c_app.commit()
    c_app.close()

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "_run_fill_job", return_value=engine.FillResult({
             "status": "closed",
             "reason": "Job is no longer accepting applications",
             "page": 1, "filled": [], "left": [], "stats": {}, "screenshot": "", "cv": "", "letter": "", "run_at": "now"
         })):
        desk.init_auto_fill_queue()
        qid = desk.enqueue_auto_fill("siteY:closed_job")
        desk.process_next_queue_item()

    c_desk = sqlite3.connect(dsk_db)
    tr = c_desk.execute("SELECT status FROM track WHERE key='siteY:closed_job'").fetchone()
    c_desk.close()
    assert tr is not None
    assert tr[0] == "archive"


# ==============================================================================
# 6. Cover letters: needed -> fill form first, write letter, show Approve/Change
# ==============================================================================
def test_cover_letters_needed_vs_optional(tmp_path):
    app_db, dsk_db = setup_stage2_dbs(tmp_path)
    c_app = sqlite3.connect(app_db)
    c_app.execute("INSERT INTO jobs VALUES('siteZ:needed', 'siteZ', 'needed', 'Greenhouse', 'http://gh/needed', 'Role Z', 'CoZ', 9, 'top', '2026-12-31', 'read', 'now')")
    c_app.commit()
    c_app.close()

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(cover_letter, "cover_need", return_value=("needed", "Form has required cover letter")), \
         patch.object(cover_letter, "write_letter", return_value={"text": "Drafted letter", "gaps": [], "unsupported": []}), \
         patch.object(desk, "_run_fill_job", return_value=engine.FillResult({
             "status": "needs_you",
             "reason": "Cover letter is needed for this application but has not been approved in Desk. STOPPED on page 1.",
             "page": 1, "filled": [], "left": [], "stats": {}, "screenshot": "", "cv": "", "letter": "", "run_at": "now"
         })):
        desk.init_auto_fill_queue()
        qid = desk.enqueue_auto_fill("siteZ:needed")
        desk.process_next_queue_item()

    c_desk = sqlite3.connect(dsk_db)
    d = desk.drafts_for(c_desk, "siteZ:needed")
    c_desk.close()
    assert d.get("cover") is not None
    assert d["cover"]["text"] == "Drafted letter"
