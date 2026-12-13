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
import cover_letter  # noqa: E402


def setup_stage4_dbs(tmp_path):
    app_db = tmp_path / "apply_stage4.sqlite"
    dsk_db = tmp_path / "desk_stage4.sqlite"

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
        CREATE TABLE submitted_applications(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, submitted_at TEXT,
            fields_json TEXT, boxes_count INTEGER, run_at TEXT);
    """)
    c_desk.commit()
    c_desk.close()

    return str(app_db), str(dsk_db)


# ==============================================================================
# 1. 'Remember this?' compares changed/typed fields and stores scoped answers
# ==============================================================================
def test_remember_this_stores_changed_answers_and_scopes_properly(tmp_path):
    app_db, dsk_db = setup_stage4_dbs(tmp_path)
    c_app = sqlite3.connect(app_db)
    c_app.execute("INSERT INTO jobs VALUES('gh:acme_1', 'gh', '1', 'Greenhouse', 'http://gh/acme', 'Python Dev', 'Acme Corp', 9, 'top', '2026-12-31', 'read', 'now')")
    # Existing stored answer for email
    c_app.execute("INSERT INTO answers VALUES('*', 'email address', 'jordan@example.com', '2026-12-01')")
    c_app.commit()
    c_app.close()

    c_desk = sqlite3.connect(dsk_db)
    c_desk.execute("INSERT INTO queue VALUES('gh:acme_1', 'gh', '1', 'Python Dev', 'Acme Corp', 'Bristol', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    c_desk.commit()
    c_desk.close()

    # Fields that were typed/changed
    current_fields = [
        {"field": "email", "question": "Email address", "value": "jordan@example.com"},  # Unchanged -> should not duplicate
        {"field": "notice", "question": "Notice period", "value": "1 month"},            # New generic -> scope *
        {"field": "why_us", "question": "Why do you want to join Acme Corp?", "value": "I admire Acme's mission."}, # Employer specific -> scope acme corp
    ]

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)):
        remembered = desk.remember_fields("gh:acme_1", current_fields)

        assert len(remembered) == 2
        scopes = {r["question"]: r["scope"] for r in remembered}
        assert scopes["Notice period"] == "*"
        assert scopes["Why do you want to join Acme Corp?"] == "acme corp"

        # Verify in apply.db
        c_app = sqlite3.connect(app_db)
        ans_rows = c_app.execute("SELECT scope, qtext, answer FROM answers").fetchall()
        c_app.close()

        stored = {(r[0], r[1]): r[2] for r in ans_rows}
        assert stored.get(("*", "notice period")) == "1 month"
        assert stored.get(("acme corp", "why do you want to join acme corp")) == "I admire Acme's mission."


# ==============================================================================
# 2. 'Remember this?' strictly excludes passwords and declarations
# ==============================================================================
def test_remember_this_excludes_passwords_and_declarations(tmp_path):
    app_db, dsk_db = setup_stage4_dbs(tmp_path)
    c_app = sqlite3.connect(app_db)
    c_app.execute("INSERT INTO jobs VALUES('gh:acme_2', 'gh', '2', 'Greenhouse', 'http://gh/acme', 'Dev', 'Acme Corp', 9, 'top', '2026-12-31', 'read', 'now')")
    c_app.commit()
    c_app.close()

    c_desk = sqlite3.connect(dsk_db)
    c_desk.execute("INSERT INTO queue VALUES('gh:acme_2', 'gh', '2', 'Dev', 'Acme Corp', 'Bristol', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    c_desk.commit()
    c_desk.close()

    sensitive_fields = [
        {"field": "pwd", "question": "Password", "value": "MySecretPassword123!"},
        {"field": "confirm_pwd", "question": "Confirm password", "value": "MySecretPassword123!"},
        {"field": "signature", "question": "Sign your name / electronic signature", "value": "Jordan Rivers"},
        {"field": "declaration", "question": "Declaration: I certify all information is accurate", "value": "Yes"},
        {"field": "legit", "question": "Preferred start date", "value": "Immediate"},
    ]

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)):
        remembered = desk.remember_fields("gh:acme_2", sensitive_fields)

        # Only the legit question should be remembered!
        assert len(remembered) == 1
        assert remembered[0]["question"] == "Preferred start date"

        c_app = sqlite3.connect(app_db)
        all_stored = c_app.execute("SELECT qtext, answer FROM answers").fetchall()
        c_app.close()

        for qtext, ans in all_stored:
            assert "password" not in qtext
            assert "signature" not in qtext
            assert "declaration" not in qtext
            assert "MySecretPassword123!" not in ans


# ==============================================================================
# 3. 'Why us?' button for written questions using AI helper with approval step
# ==============================================================================
def test_why_us_ai_helper_with_approval_step(tmp_path):
    app_db, dsk_db = setup_stage4_dbs(tmp_path)
    c_app = sqlite3.connect(app_db)
    c_app.execute("INSERT INTO jobs VALUES('gh:acme_3', 'gh', '3', 'Greenhouse', 'http://gh/acme', 'Dev', 'Acme Corp', 9, 'top', '2026-12-31', 'read', 'now')")
    c_app.commit()
    c_app.close()

    c_desk = sqlite3.connect(dsk_db)
    c_desk.execute("INSERT INTO queue VALUES('gh:acme_3', 'gh', '3', 'Dev', 'Acme Corp', 'Bristol', 9, 'top', '', '', 'http://j', 'http://a', '2026-12-31', '', 'Greenhouse', 'http://f')")
    c_desk.commit()
    c_desk.close()

    qtext = "Why do you want to work at Acme Corp?"

    with patch.object(desk, "DESK_DB", Path(dsk_db)), \
         patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(cover_letter, "write_letter", return_value={"text": "I want to work at Acme because of its culture.", "gaps": [], "unsupported": []}):

        # 1. Click "Why us?" (drafts the answer)
        res_draft = desk.draft_why_us_answer("gh:acme_3", qtext, word_limit=150)
        assert res_draft["text"] == "I want to work at Acme because of its culture."

        # Verify draft saved in desk.sqlite as unapproved AI draft
        c_desk = sqlite3.connect(dsk_db)
        d = desk.drafts_for(c_desk, "gh:acme_3")
        c_desk.close()
        norm_q = apply.norm(qtext)
        assert norm_q in d["answers"]
        assert d["answers"][norm_q]["source"] == "ai"

        # Answer must NOT be in answers table yet (requires approval step!)
        c_app = sqlite3.connect(app_db)
        stored_before = c_app.execute("SELECT answer FROM answers WHERE qtext=?", (norm_q,)).fetchone()
        c_app.close()
        assert stored_before is None

        # 2. User reviews and approves the answer
        desk.approve_why_us_answer("gh:acme_3", qtext, "I want to work at Acme because of its great culture and values.")

        # Now it is approved and saved to answers table scoped to employer!
        c_app = sqlite3.connect(app_db)
        stored_after = c_app.execute("SELECT scope, answer FROM answers WHERE qtext=?", (norm_q,)).fetchone()
        c_app.close()
        assert stored_after is not None
        assert stored_after[0] == "acme corp"
        assert stored_after[1] == "I want to work at Acme because of its great culture and values."
