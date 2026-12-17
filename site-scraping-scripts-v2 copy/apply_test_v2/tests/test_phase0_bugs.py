import io
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

APPLY_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPLY_DIR))
sys.path.insert(0, str(APPLY_DIR.parent))

# Ensure tests never touch apply.sqlite
os.environ["APPLY_DB"] = ":memory:"

import apply
import cv_render
import desk
import keychain
from fillers import engine


def test_bug1_desk_timeout_bytes():
    """desk.py run_fill should handle TimeoutExpired with bytes stdout without TypeError."""
    ex = subprocess.TimeoutExpired(cmd="dummy", timeout=300, output=b"partial bytes stdout\n")
    with patch("subprocess.run", side_effect=ex):
        code, out = desk.run_fill("dummy:123")
        assert code == 1
        assert "partial bytes stdout" in out
        assert "Stopped after 5 minutes" in out
        assert isinstance(out, str)


def test_bug2_greenhouse_can_autofill_unread():
    """A Greenhouse job that was not read should NOT show 'can_autofill' = True."""
    with patch.object(desk, "row_by_key", return_value={"platform": "Greenhouse"}):
        with patch.object(apply, "db") as mock_db:
            mock_conn = MagicMock()
            mock_db.return_value = mock_conn
            # Simulating no row in jobs table yet
            mock_conn.execute.return_value.fetchone.return_value = None
            assert desk.can_autofill("ats:greenhouse:dummy:1") is False

            # Simulating row in jobs table with state='browser' (not 'read')
            mock_conn.execute.return_value.fetchone.return_value = ("Greenhouse", "browser")
            assert desk.can_autofill("ats:greenhouse:dummy:1") is False

            # Simulating row in jobs table with state='read'
            mock_conn.execute.return_value.fetchone.return_value = ("Greenhouse", "read")
            assert desk.can_autofill("ats:greenhouse:dummy:1") is True


def test_bug3_file_field_key_browser_field():
    """Browser-read file fields like 'p1:resume' should map to cv_file."""
    assert apply.file_field_key("p1:resume") == "cv_file"
    assert apply.file_field_key("p2:cover_letter") == "cover_letter_file"
    assert apply.file_field_key("resume") == "cv_file"

    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE answers(scope, qtext, answer, saved_at)")
    me = {"cv_file": "/tmp/cv.pdf", "cover_letter_file": "/tmp/cl.pdf"}
    ans, src = apply.answer_for(c, me, "k", "comp", "p1:resume", "Resume / CV", "file")
    assert ans == "/tmp/cv.pdf"
    assert src == "applicant.json"


def test_bug4_continue_does_not_overwrite_page1_real_code():
    """--continue must call real engine.run and must not overwrite page 1's saved questions."""
    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE questions(key TEXT, pos INTEGER, field TEXT, label TEXT, kind TEXT, required INTEGER,
        options TEXT, word_limit INTEGER, PRIMARY KEY(key, field));
    CREATE TABLE jobs(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, platform TEXT, form_url TEXT, title TEXT,
        company TEXT, score INTEGER, band TEXT, deadline TEXT, state TEXT, read_at TEXT);
    CREATE TABLE answers(scope TEXT, qtext TEXT, answer TEXT, saved_at TEXT, PRIMARY KEY(scope, qtext));
    """)

    # Record page 1 in database
    engine.record(c, "job:1", 1, [{"field": "first_name", "label": "Page 1 First Name", "kind": "text", "req": 1, "opts": []}])

    class DummyPage:
        def wait_for_timeout(self, ms): pass
        @property
        def frames(self): return []
        @property
        def url(self): return "http://example.com/page2"

    page = DummyPage()
    mod = MagicMock(spec=[])
    opts = MagicMock(cont=True, max_pages=1, wait=1)
    ctx = {"opts": opts, "c": c, "key": "job:1", "comp": "Acme", "me": {}, "test": True, "mod": mod}

    # Call real engine.run with scan returning page 2 questions
    with patch.object(engine, "scan", return_value=[{"field": "first_name", "label": "Page 2 First Name", "kind": "text", "req": 1, "opts": []}]):
        with patch.object(engine, "dismiss_cookies"):
            with patch.object(engine, "password_boxes", return_value=0):
                with patch.object(engine, "robot_check", return_value=False):
                    with patch.object(engine, "code_step", return_value=False):
                        with patch.object(engine, "looks_like_review", return_value=False):
                            with patch.object(engine, "job_gone", return_value=False):
                                with patch.object(engine, "headings", return_value=["Step 2"]):
                                    with patch.object(engine, "fill_page", return_value=(1, 0, 0)):
                                        with patch.object(engine, "find_next", return_value=(None, None)):
                                            with patch.object(engine, "has_submit", return_value=[]):
                                                engine.run(page, mod, ctx)

    # Check database: page 1 question must be preserved at pos 100, page 2 recorded at pos 200
    rows = c.execute("select pos, field, label from questions where key='job:1' order by pos").fetchall()
    assert len(rows) == 2, f"Expected 2 rows, got {rows}"
    assert rows[0] == (100, "p1:first_name", "Page 1 First Name")
    assert rows[1] == (200, "p2:first_name", "Page 2 First Name")


def test_bug5_keychain_platform_with_spaces_real_code():
    """Keychain hint in engine.py and CLI parsing in keychain.py must handle platforms with spaces."""
    # 1. Test real engine.handle_account output when platform has spaces
    page = MagicMock()
    ctx = {
        "platform": "Civil Service Jobs",
        "tenant": "dwp",
        "test": False,
        "opts": MagicMock(create_account=False, wait=0),
        "me": {"email": "alex@example.com"}
    }

    buf = io.StringIO()
    with patch("sys.stdout", buf):
        with patch.object(engine, "password_boxes", return_value=1):
            with patch.object(keychain, "get", return_value=None):
                with patch.object(engine, "wait_until", return_value=False):
                    engine.handle_account(page, ctx)

    output = buf.getvalue()
    # Must quote "Civil Service Jobs" in the hint so it does not split into 3 args
    assert 'python keychain.py set "Civil Service Jobs" dwp' in output

    # 2. Test real keychain.main execution parsing unquoted and quoted multi-word platform
    with patch("sys.argv", ["keychain.py", "delete", "civil", "service", "jobs", "dwp"]):
        with patch.object(keychain, "delete", return_value=True) as mock_del:
            with patch.object(keychain, "my_email", return_value="alex@example.com"):
                keychain.main()
                mock_del.assert_called_once_with("civil service jobs", "dwp", "alex@example.com")


def test_bug6_todo_status_agreement():
    """todo and status must agree on missing profile questions and extra profile fields."""
    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE jobs(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, platform TEXT, form_url TEXT, title TEXT,
        company TEXT, score INTEGER, band TEXT, deadline TEXT, state TEXT, read_at TEXT);
    CREATE TABLE questions(key TEXT, pos INTEGER, field TEXT, label TEXT, kind TEXT, required INTEGER,
        options TEXT, word_limit INTEGER, PRIMARY KEY(key, field));
    CREATE TABLE answers(scope TEXT, qtext TEXT, answer TEXT, saved_at TEXT, PRIMARY KEY(scope, qtext));
    """)

    c.execute("insert into jobs values('job:1', 'site', '1', 'Workday', '', 'Role', 'Comp', 90, 'Strong', '', 'read', '')")
    c.execute("insert into questions values('job:1', 1, 'dob', 'Date of birth', 'text', 1, '[]', null)")
    c.execute("insert into questions values('job:1', 2, 'p_line1', 'Address line 1', 'text', 1, '[]', null)")

    # When me has date_of_birth and address_line1:
    me = {"date_of_birth": "2000-01-01", "address_line1": "10 Downing St"}
    assert apply.profile_key("Date of birth") == "date_of_birth"
    assert apply.profile_key("Address line 1") == "address_line1"

    # answer_for should resolve them
    ans1, _ = apply.answer_for(c, me, "job:1", "Comp", "dob", "Date of birth", "text")
    ans2, _ = apply.answer_for(c, me, "job:1", "Comp", "p_line1", "Address line 1", "text")
    assert ans1 == "2000-01-01"
    assert ans2 == "10 Downing St"

    # readiness should report 0 missing
    miss = apply.readiness(c, me, "job:1", "Comp")
    assert miss == []


def test_bug7_cmd_fill_no_job_exits_cleanly():
    """apply.py fill with no job and no url should exit with a clean message, not AttributeError."""
    args = MagicMock()
    args.job = None
    args.url = None
    args.test = False
    args.me = None

    with pytest.raises(SystemExit) as exc_info:
        apply.cmd_fill(args)
    assert "Give a job key" in str(exc_info.value)


def test_bug8_cv_render_flags_oversize():
    """cv_render.build must return warning and oversize flag if pages > 1."""
    with patch.object(cv_render, "html_to_pdf") as mock_pdf:
        with patch.object(cv_render, "pdf_pages", return_value=2):
            res = cv_render.build("dummy:1", "job text", out_dir="/tmp/cv_test", cv_path=str(APPLY_DIR / "me" / "cv.json"))
            assert res["pages"] == 2
            assert res.get("oversize") is True
            assert "pages" in res.get("warning", "")


def test_bug9_desk_wording_updated():
    """Outdated 'Greenhouse only' in desk.py documentation/strings should be updated."""
    text = (APPLY_DIR / "desk.py").read_text(encoding="utf-8")
    assert "Greenhouse only" not in text
    assert "Greenhouse: apply.py fill; others: opens the link" not in text


def test_placeholder_database_safety():
    """apply.portal should not crash when portals.sqlite is an empty placeholder."""
    res = apply.portal("site", "job1")
    assert res == ("", "")
