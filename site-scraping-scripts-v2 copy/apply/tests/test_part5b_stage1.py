import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APPLY_DIR = HERE.parent
ROOT = APPLY_DIR.parent
sys.path.insert(0, str(APPLY_DIR))

import apply  # noqa: E402
import desk  # noqa: E402
import fillers  # noqa: E402
from fillers import engine  # noqa: E402
from fillers import greenhouse  # noqa: E402


FAKE_ME = {
    "first_name": "Jordan",
    "last_name": "Rivers",
    "email": "jordan.rivers@example.com",
    "phone": "+44 7700 900555",
    "location": "Bristol",
    "city": "Bristol",
    "country": "United Kingdom",
    "cv_file": "/tmp/fake_legacy_cv.pdf",
    "skills": "Python; SQL",
    "gender": "Female",
}


@pytest.fixture(scope="module")
def browser():
    if not os.path.exists("/tmp/chromium"):
        pytest.skip("Chromium not available at /tmp/chromium")
    env = {
        **os.environ,
        "LD_LIBRARY_PATH": "/tmp/chrome_libs/lib",
        "VK_ICD_FILENAMES": "/tmp/chrome_libs/lib/vk_swiftshader_icd.json",
    }
    with sync_playwright() as p:
        b = p.chromium.launch(
            executable_path="/tmp/chromium",
            args=["--disable-gpu", "--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader"],
            env=env,
        )
        yield b
        b.close()


def setup_dbs(tmp_path, key="gh:test"):
    apply_db = tmp_path / "apply_test.sqlite"
    desk_db = tmp_path / "desk_test.sqlite"
    c_app = sqlite3.connect(apply_db)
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
    for k in [key, "gh:s1_q1", "gh:s1_q2", "gh:s1_advert", "gh:s1_cverr", "gh:s1_timeout"]:
        c_app.execute("INSERT OR REPLACE INTO jobs VALUES(?, 'gh', '1', 'Greenhouse', 'http://local/gh', 'Dev', 'Acme', 9, 'top', '2026-12-31', 'read', 'now')", (k,))
    c_app.commit()
    c_app.close()

    c_desk = sqlite3.connect(desk_db)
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
    for k in [key, "gh:s1_q1", "gh:s1_q2", "gh:s1_advert", "gh:s1_cverr", "gh:s1_timeout"]:
        c_desk.execute("INSERT OR REPLACE INTO queue VALUES(?, 'gh', '1', 'Dev', 'Acme', 'Bristol', 9, 'top', '', '', 'http://local/gh', 'http://local/gh', '2026-12-31', '', 'Greenhouse', 'http://local/gh')", (k,))
    c_desk.commit()
    c_desk.close()
    return str(apply_db), str(desk_db)


# ==============================================================================
# Stage 1 - Fault 1: Dropdown created on click & question table duplication
# ==============================================================================
def test_s1_dropdown_created_on_click_with_stored_question(browser, tmp_path):
    """Dropdown where options exist only after click, with stored question row. Greenhouse must not leave p1: duplicate."""
    app_db, dsk_db = setup_dbs(tmp_path, "gh:s1_q1")
    con = sqlite3.connect(app_db)
    # Stored question row from initial read
    con.execute("INSERT INTO questions VALUES('gh:s1_q1', 1, 'gender', 'Gender', 'choice', 1, '[\"Man\", \"Woman\", \"Decline to self-identify\"]', NULL)")
    con.commit()
    con.close()

    # Real React-Select behavior: NO .select__option exists in DOM initially
    html = """
    <html><body>
    <form>
      <label for="gender">Gender *</label>
      <div class="select__control" id="gender_control">
        <input type="text" id="gender" name="gender" role="combobox" autocomplete="off"
               onclick="if (!document.getElementById('opt-0')) {
                 const m = document.createElement('div'); m.id='menu';
                 m.innerHTML = '<div id=\\'opt-0\\' class=\\'select__option\\'>Man</div>' +
                               '<div id=\\'opt-1\\' class=\\'select__option\\'>Woman</div>' +
                               '<div id=\\'opt-2\\' class=\\'select__option\\'>Decline to self-identify</div>';
                 this.parentElement.appendChild(m);
                 document.getElementById('opt-0').onclick = () => { selectVal('Man'); };
                 document.getElementById('opt-1').onclick = () => { selectVal('Woman'); };
                 document.getElementById('opt-2').onclick = () => { selectVal('Decline to self-identify'); };
               }">
      </div>
    </form>
    <script>
      function selectVal(val) {
        const sv = document.createElement('div');
        sv.className = 'select__single-value';
        sv.innerText = val;
        document.getElementById('gender_control').appendChild(sv);
        document.getElementById('gender').value = '';
        const m = document.getElementById('menu');
        if (m) m.remove();
      }
    </script>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    # Initial check: NO option elements exist in DOM before interaction
    assert page.locator(".select__option").count() == 0

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:s1_q1", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    chosen = page.locator(".select__single-value").inner_text() if page.locator(".select__single-value").count() else ""
    page.close()

    assert chosen == "Woman"

    # Check questions table: MUST NOT leave duplicate p1: question rows for Greenhouse
    con = sqlite3.connect(app_db)
    q_rows = con.execute("SELECT field, label, options FROM questions WHERE key='gh:s1_q1'").fetchall()
    con.close()
    p1_rows = [r for r in q_rows if r[0].startswith("p1:")]
    assert len(p1_rows) == 0, f"Found unexpected duplicate question rows: {p1_rows}"


def test_s1_dropdown_created_on_click_without_stored_question_man_male(browser, tmp_path):
    """Dropdown where options exist only after click, WITHOUT stored question row, matching 'Man' -> 'Male'."""
    app_db, dsk_db = setup_dbs(tmp_path, "gh:s1_q2")
    # Note: NO questions row stored in DB for gh:s1_q2!

    html = """
    <html><body>
    <form>
      <label for="gender">Gender *</label>
      <div class="select__control" id="gender_control">
        <input type="text" id="gender" name="gender" role="combobox" autocomplete="off"
               onclick="if (!document.getElementById('opt-0')) {
                 const m = document.createElement('div'); m.id='menu';
                 m.innerHTML = '<div id=\\'opt-0\\' class=\\'select__option\\'>Male</div>' +
                               '<div id=\\'opt-1\\' class=\\'select__option\\'>Female</div>';
                 this.parentElement.appendChild(m);
                 document.getElementById('opt-0').onclick = () => { selectVal('Male'); };
                 document.getElementById('opt-1').onclick = () => { selectVal('Female'); };
               }">
      </div>
    </form>
    <script>
      function selectVal(val) {
        const sv = document.createElement('div');
        sv.className = 'select__single-value';
        sv.innerText = val;
        document.getElementById('gender_control').appendChild(sv);
        document.getElementById('gender').value = '';
        const m = document.getElementById('menu');
        if (m) m.remove();
      }
    </script>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    assert page.locator(".select__option").count() == 0

    me_man = dict(FAKE_ME, gender="Man")

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:s1_q2", page=page, me=me_man, watch=False, platform="Greenhouse")

    chosen = page.locator(".select__single-value").inner_text() if page.locator(".select__single-value").count() else ""
    page.close()

    assert chosen == "Male"


# ==============================================================================
# Stage 1 - Fault 2: Job advert with no form, only Apply now / search box
# ==============================================================================
def test_s1_job_advert_with_only_apply_button_never_returns_ready(browser, tmp_path):
    """Job advert with no form boxes, only 'Apply now' or search box, must NOT return ready_to_submit."""
    app_db, dsk_db = setup_dbs(tmp_path, "gh:s1_advert")

    html = """
    <html><body>
    <header>
      <input type="search" name="searchKeyword" placeholder="Search jobs...">
    </header>
    <main>
      <h1>Senior Python Developer</h1>
      <p>Great company looking for developers. Come work with us!</p>
      <a href="/apply-step1" class="btn" id="apply_now">Apply now</a>
    </main>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:s1_advert", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    page.close()
    # On 6d26a38, this returned ready_to_submit!
    assert res["status"] in ("needs_you", "stuck")
    assert res["status"] != "ready_to_submit"


# ==============================================================================
# Stage 1 - Fault 3: Failed CV build recorded in fill_runs
# ==============================================================================
def test_s1_failed_cv_build_is_saved_in_fill_runs(browser, tmp_path):
    """When tailored CV build fails, fill_runs must record the failure message, not pretend legacy CV succeeded."""
    app_db, dsk_db = setup_dbs(tmp_path, "gh:s1_cverr")

    html = """
    <html><body>
    <form>
      <label for="first_name">First Name *</label>
      <input type="text" id="first_name" name="first_name" required>
      <label for="resume">Resume/CV</label>
      <input type="file" id="resume" name="resume">
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    def fail_cv(key, pdf):
        raise RuntimeError("Typst compilation failed: missing fonts")

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)), \
         patch.object(desk, "cv_build", side_effect=fail_cv):
        res = apply.fill_job(key="gh:s1_cverr", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    page.close()

    con = sqlite3.connect(app_db)
    run_row = con.execute("SELECT status, cv_file, reason FROM fill_runs WHERE key='gh:s1_cverr'").fetchone()
    con.close()

    assert run_row is not None
    # On 6d26a38, run_row[1] was "fake_legacy_cv.pdf", with no mention of failed build!
    assert "fail" in run_row[1].lower() or "missing fonts" in run_row[1].lower() or "error" in run_row[1].lower()

    # Desk at-a-glance page must show the CV failure
    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        glance_html = desk.fill_glance_page("gh:s1_cverr")

    assert "missing fonts" in glance_html or "failed" in glance_html.lower()


# ==============================================================================
# Stage 1 - Fault 4: Desk timeout fallback keeps exact run_at & shows boxes
# ==============================================================================
def test_s1_desk_timeout_fallback_keeps_exact_run_at_and_shows_boxes(tmp_path):
    """After 300s kill, fallback run row must share the exact run_at with boxes and not count past runs."""
    app_db, dsk_db = setup_dbs(tmp_path, "gh:s1_timeout")
    con = sqlite3.connect(app_db)
    # Simulate an earlier run from yesterday with 5 boxes
    con.execute("INSERT INTO fills(key, run_at, page, field, question, value, source, required, why_blank) VALUES('gh:s1_timeout', '2026-12-09 10:00:00', 1, 'f1', 'Q1', 'old_val', 'stored', 1, '')")
    con.execute("INSERT INTO fill_runs(key, run_at, status, reason, page, cv_file, cv_pages, letter_action, filled_count, left_count, screenshot) VALUES('gh:s1_timeout', '2026-12-09 10:00:00', 'ready_to_submit', 'old run', 1, 'cv.pdf', 1, '', 1, 0, '')")

    # Current run starts
    curr_run_at = "2026-12-10 14:00:00"
    con.execute("INSERT INTO fill_runs(key, run_at, status, reason, page, cv_file, cv_pages, letter_action, filled_count, left_count, screenshot) VALUES('gh:s1_timeout', ?, 'running', 'in progress', 1, 'cv.pdf', 1, '', 0, 0, '')", (curr_run_at,))
    con.execute("INSERT INTO fills(key, run_at, page, field, question, value, source, required, why_blank) VALUES('gh:s1_timeout', ?, 1, 'first_name', 'First Name', 'Jordan', 'stored', 1, '')", (curr_run_at,))
    con.execute("INSERT INTO fills(key, run_at, page, field, question, value, source, required, why_blank) VALUES('gh:s1_timeout', ?, 1, 'last_name', 'Last Name', 'Rivers', 'stored', 1, '')", (curr_run_at,))
    con.commit()
    con.close()

    # Now simulate Desk timeout in desk.run_fill
    import subprocess
    fake_timeout = subprocess.TimeoutExpired(cmd=["apply.py", "fill"], timeout=300, output=b"filling...", stderr=b"")

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)), \
         patch("subprocess.run", side_effect=fake_timeout):
        code, out = desk.run_fill("gh:s1_timeout")

    con = sqlite3.connect(app_db)
    latest_run = con.execute("SELECT run_at, status, filled_count FROM fill_runs WHERE key='gh:s1_timeout' ORDER BY id DESC LIMIT 1").fetchone()
    con.close()

    assert latest_run is not None
    # Must preserve the exact run_at of the interrupted run (not a new timestamp)
    assert latest_run[0] == curr_run_at
    assert latest_run[1] == "error"
    # Must show 2 filled boxes (not counting the 1 from yesterday's run)
    assert latest_run[2] == 2

    # At-a-glance page must show the 2 boxes filled before the kill
    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        glance = desk.fill_glance_page("gh:s1_timeout")

    assert "First Name" in glance
    assert "Jordan" in glance
    assert "Last Name" in glance
    assert "Rivers" in glance
    assert "old_val" not in glance
