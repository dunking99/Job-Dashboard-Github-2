import json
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


def setup_stage3_dbs(tmp_path):
    app_db = tmp_path / "apply_stage3.sqlite"
    dsk_db = tmp_path / "desk_stage3.sqlite"

    c_app = sqlite3.connect(app_db)
    c_app.executescript("""
        CREATE TABLE jobs(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, platform TEXT, form_url TEXT, title TEXT,
            company TEXT, score INTEGER, band TEXT, deadline TEXT, state TEXT, read_at TEXT);
        CREATE TABLE questions(key TEXT, pos INTEGER, field TEXT, label TEXT, kind TEXT, required INTEGER,
            options TEXT, word_limit INTEGER, PRIMARY KEY(key, field));
        CREATE TABLE answers(scope TEXT, qtext TEXT, answer TEXT, saved_at TEXT, PRIMARY KEY(scope, qtext));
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
# 1. CSRF/Origin check on POSTs
# ==============================================================================
def test_csrf_origin_check_on_posts(tmp_path):
    app_db, dsk_db = setup_stage3_dbs(tmp_path)
    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)):
        # Allowed origins
        assert desk.is_origin_allowed("http://127.0.0.1:8513") is True
        assert desk.is_origin_allowed("http://localhost:8500") is True
        assert desk.is_origin_allowed("https://8513-sandbox123.e2b.app") is False

        # Untrusted origins
        assert desk.is_origin_allowed("http://evil.com") is False
        assert desk.is_origin_allowed("https://malicious-site.org") is False


# ==============================================================================
# 2. Desk four lists: To apply, Needs you, Applications, Archive
# ==============================================================================
def test_desk_four_lists(tmp_path):
    app_db, dsk_db = setup_stage3_dbs(tmp_path)
    c_desk = sqlite3.connect(dsk_db)
    # 1 job to apply
    c_desk.execute("INSERT INTO queue VALUES('s:to_apply', 's', '1', 'Engineer', 'Acme', 'London', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    # 1 job needs you (has auto_fill_queue or fill_runs with needs_you)
    c_desk.execute("INSERT INTO queue VALUES('s:needs_you', 's', '2', 'Dev', 'BetaCorp', 'London', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    # 1 job in applications (applied)
    c_desk.execute("INSERT INTO queue VALUES('s:applied', 's', '3', 'Analyst', 'GammaCorp', 'London', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    c_desk.execute("INSERT INTO track VALUES('s:applied', 'applied', '2026-12-10 12:00:00', '2026-12-10 12:00:00', '')")
    # 1 job archived
    c_desk.execute("INSERT INTO queue VALUES('s:archived', 's', '4', 'Manager', 'DeltaCorp', 'London', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    c_desk.execute("INSERT INTO track VALUES('s:archived', 'archive', '2026-12-10 12:00:00', '2026-12-10 12:00:00', '')")
    c_desk.commit()
    c_desk.close()

    c_app = sqlite3.connect(app_db)
    c_app.execute("INSERT INTO fill_runs(key, run_at, status, reason, page, cv_file, cv_pages, letter_action, filled_count, left_count) VALUES('s:needs_you', '2026-12-10 10:00:00', 'needs_you', 'Required field blank', 1, '', 1, '', 2, 1)")
    c_app.commit()
    c_app.close()

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)):
        desk.init_auto_fill_queue()

        lists = desk.get_desk_four_lists()
        assert "to_apply" in lists
        assert "needs_you" in lists
        assert "applications" in lists
        assert "archive" in lists

        to_apply_keys = [r["key"] for r in lists["to_apply"]]
        needs_you_keys = [r["key"] for r in lists["needs_you"]]
        apps_keys = [r["key"] for r in lists["applications"]]
        arch_keys = [r["key"] for r in lists["archive"]]

        assert "s:to_apply" in to_apply_keys
        assert "s:needs_you" in needs_you_keys
        assert "s:applied" in apps_keys
        assert "s:archived" in arch_keys


# ==============================================================================
# 3. 'I've submitted it' button moves to Applications with dated immutable copy
# ==============================================================================
def test_submitted_button_creates_immutable_copy(tmp_path):
    app_db, dsk_db = setup_stage3_dbs(tmp_path)
    c_app = sqlite3.connect(app_db)
    c_app.execute("INSERT INTO fills(key, run_at, page, field, question, value, source, required) VALUES('site:sub1', '2026-12-10 11:00:00', 1, 'email', 'Email Address', 'alex@example.com', 'applicant.json', 1)")
    c_app.execute("INSERT INTO fills(key, run_at, page, field, question, value, source, required) VALUES('site:sub1', '2026-12-10 11:00:00', 1, 'name', 'Full Name', 'Alex Taylor', 'applicant.json', 1)")
    c_app.commit()
    c_app.close()

    c_desk = sqlite3.connect(dsk_db)
    c_desk.execute("INSERT INTO queue VALUES('site:sub1', 'site', 'sub1', 'Dev', 'TargetCo', 'London', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    c_desk.commit()
    c_desk.close()

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)):
        desk.init_auto_fill_queue()

        # Call record_submission
        desk.record_submission("site:sub1")

        c_desk = sqlite3.connect(dsk_db)
        tr = c_desk.execute("SELECT status, applied_at FROM track WHERE key='site:sub1'").fetchone()
        sub = c_desk.execute("SELECT submitted_at, fields_json, boxes_count FROM submitted_applications WHERE key='site:sub1'").fetchone()
        c_desk.close()

        assert tr is not None
        assert tr[0] == "applied"
        assert tr[1] is not None

        assert sub is not None
        submitted_at, fields_json, cnt = sub
        assert cnt == 2
        saved_fields = json.loads(fields_json)
        assert len(saved_fields) == 2
        assert any(f["field"] == "email" and f["value"] == "alex@example.com" for f in saved_fields)


# ==============================================================================
# 4. Duplicate employer warning before second application
# ==============================================================================
def test_duplicate_employer_warning(tmp_path):
    app_db, dsk_db = setup_stage3_dbs(tmp_path)
    c_desk = sqlite3.connect(dsk_db)
    # Earlier application already submitted for 'Google'
    c_desk.execute("INSERT INTO queue VALUES('site:goog1', 'site', '1', 'Software Engineer', 'Google', 'London', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    c_desk.execute("INSERT INTO track VALUES('site:goog1', 'applied', '2026-12-01 10:00:00', '2026-12-01 10:00:00', '')")

    # Second job from 'Google'
    c_desk.execute("INSERT INTO queue VALUES('site:goog2', 'site', '2', 'Site Reliability Engineer', 'Google', 'London', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    c_desk.commit()
    c_desk.close()

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)):
        desk.init_auto_fill_queue()

        # Check duplicate employer warning for site:goog2
        warning = desk.duplicate_employer_warning("site:goog2")
        assert warning is not None
        assert "Google" in warning
        assert "already" in warning.lower()

        # Job with no earlier application has no warning
        no_warn = desk.duplicate_employer_warning("site:goog1")
        # site:goog1 is the original one, not a duplicate
        no_warn2 = desk.duplicate_employer_warning("nonexistent:job")
        assert no_warn2 is None
