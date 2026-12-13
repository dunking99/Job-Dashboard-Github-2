import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APPLY_DIR = HERE.parent
ROOT = APPLY_DIR.parent
sys.path.insert(0, str(APPLY_DIR))

import apply  # noqa: E402
import cv_render  # noqa: E402
import desk  # noqa: E402
import fillers  # noqa: E402
from fillers import engine  # noqa: E402
import keychain  # noqa: E402

# Fictional applicant details (no real data from me/ files)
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


def setup_test_dbs(tmp_path):
    apply_db_path = tmp_path / "apply_test.sqlite"
    desk_db_path = tmp_path / "desk_test.sqlite"
    con = sqlite3.connect(apply_db_path)
    con.executescript("""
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
    con.close()

    con_desk = sqlite3.connect(desk_db_path)
    con_desk.executescript("""
        CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE drafts(key TEXT, kind TEXT, qtext TEXT, text TEXT, source TEXT, updated_at TEXT, label TEXT, file TEXT, PRIMARY KEY(key, kind, qtext));
        CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT);
        CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, key TEXT, event TEXT);
    """)
    con_desk.close()

    return apply_db_path, desk_db_path


GREENHOUSE_HTML = """
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Greenhouse Application</title></head>
<body>
<div id="application_form">
  <form id="app_form">
    <label for="first_name">First Name *</label>
    <input type="text" id="first_name" name="first_name" required>

    <label for="last_name">Last Name *</label>
    <input type="text" id="last_name" name="last_name" required>

    <label for="email">Email *</label>
    <input type="email" id="email" name="email" required>

    <label for="phone">Phone</label>
    <input type="text" id="phone" name="phone">

    <!-- Location picker with react-select simulation -->
    <label for="candidate-location">Location (City) *</label>
    <div class="select__control">
      <input type="text" id="candidate-location" name="location">
      <div id="react-select-candidate-location-option-0" class="select__option" style="display:none;" onclick="document.getElementById('candidate-location').value='Bristol, United Kingdom'; const sv = document.createElement('div'); sv.className='select__single-value'; sv.innerText='Bristol, United Kingdom'; this.parentElement.appendChild(sv); this.style.display='none';">Bristol, United Kingdom</div>
    </div>

    <!-- Searchable dropdown simulation -->
    <label for="gender">Gender</label>
    <div class="select__control">
      <input type="text" id="gender" name="gender" role="combobox">
      <div id="react-select-gender-option-0" class="select__option" style="display:none;" onclick="document.getElementById('gender').value='Female'; this.style.display='none';">Female</div>
    </div>

    <!-- Multichoice tick boxes -->
    <fieldset>
      <legend>Which skills do you have?</legend>
      <label><input type="checkbox" name="skills" value="Python"> Python</label>
      <label><input type="checkbox" name="skills" value="SQL"> SQL</label>
      <label><input type="checkbox" name="skills" value="Ruby"> Ruby</label>
    </fieldset>

    <!-- File upload -->
    <label for="resume">Resume / CV *</label>
    <input type="file" id="resume" name="resume" required>

    <button type="button" id="submit_btn" onclick="window.__submitted = true;">Submit Application</button>
  </form>
</div>
<script>
  window.__submitted = false;
  // Hook location input to show option
  document.getElementById('candidate-location').addEventListener('input', function() {
    document.getElementById('react-select-candidate-location-option-0').style.display = 'block';
  });
  // Hook gender input to show option
  document.getElementById('gender').addEventListener('input', function() {
    document.getElementById('react-select-gender-option-0').style.display = 'block';
  });
</script>
</body>
</html>
"""


def test_greenhouse_parity_comparison(browser, tmp_path):
    """Prove that Greenhouse filled by the old code and the new engine produce identical DOM values."""
    cv_file = tmp_path / "sample_cv.pdf"
    cv_file.write_bytes(b"%PDF-1.4 dummy cv")

    # 1. Fill using OLD code (gh_fill_one)
    page_old = browser.new_page()
    page_old.set_content(GREENHOUSE_HTML)
    apply.COUNTRY["value"] = "United Kingdom"

    # Run old gh_fill_one on each question
    apply.gh_fill_one(page_old, "first_name", "text", "Jordan", [])
    apply.gh_fill_one(page_old, "last_name", "text", "Rivers", [])
    apply.gh_fill_one(page_old, "email", "text", "jordan.rivers@example.com", [])
    apply.gh_fill_one(page_old, "phone", "text", "+44 7700 900555", [])
    apply.gh_fill_one(page_old, "candidate-location", "location", "Bristol", [])
    apply.gh_fill_one(page_old, "gender", "choice", "Female", ["Female", "Male", "Other"])
    apply.gh_fill_one(page_old, "skills", "multichoice", "Python; SQL", ["Python", "SQL", "Ruby"])
    apply.gh_fill_one(page_old, "resume", "file", str(cv_file), [])

    old_vals = {
        "first_name": page_old.locator("#first_name").input_value(),
        "last_name": page_old.locator("#last_name").input_value(),
        "email": page_old.locator("#email").input_value(),
        "phone": page_old.locator("#phone").input_value(),
        "location": page_old.locator("#candidate-location").input_value(),
        "gender": page_old.locator("#gender").input_value(),
        "skills_python": page_old.locator("input[name='skills'][value='Python']").is_checked(),
        "skills_sql": page_old.locator("input[name='skills'][value='SQL']").is_checked(),
        "skills_ruby": page_old.locator("input[name='skills'][value='Ruby']").is_checked(),
        "resume": page_old.evaluate("document.getElementById('resume').files[0].name"),
    }
    page_old.close()

    # 2. Fill using NEW engine (fillers.get('Greenhouse') + engine.fill_page)
    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)
    con.execute("INSERT INTO answers VALUES('*', 'which skills do you have', 'Python; SQL', '2026-12-10')")
    con.commit()

    page_new = browser.new_page()
    page_new.set_content(GREENHOUSE_HTML)

    class FakeOpts:
        watch = True
        test = False
        cont = False
        create_account = False
        wait = 60
        max_pages = 10
        screenshot = None

    ctx = {
        "c": con,
        "me": FAKE_ME,
        "key": "gh:test_parity",
        "comp": "Acme",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "acme",
        "tailored_cv": str(cv_file),
        "cv_pages": 1,
        "run_at": "2026-12-10 12:00:00",
        "filled_items": [],
        "left_items": [],
    }

    fields = engine.scan(page_new)
    engine.fill_page(page_new, ctx, fields)

    new_vals = {
        "first_name": page_new.locator("#first_name").input_value(),
        "last_name": page_new.locator("#last_name").input_value(),
        "email": page_new.locator("#email").input_value(),
        "phone": page_new.locator("#phone").input_value(),
        "location": page_new.locator("#candidate-location").input_value(),
        "gender": page_new.locator("#gender").input_value(),
        "skills_python": page_new.locator("input[name='skills'][value='Python']").is_checked(),
        "skills_sql": page_new.locator("input[name='skills'][value='SQL']").is_checked(),
        "skills_ruby": page_new.locator("input[name='skills'][value='Ruby']").is_checked(),
        "resume": page_new.evaluate("document.getElementById('resume').files[0].name"),
    }
    page_new.close()
    con.close()

    # Compare old and new values: MUST BE IDENTICAL
    assert old_vals == new_vals
    assert old_vals["first_name"] == "Jordan"
    assert old_vals["location"] == "Bristol, United Kingdom"
    assert old_vals["gender"] == "Female"
    assert old_vals["skills_python"] is True
    assert old_vals["skills_sql"] is True
    assert old_vals["skills_ruby"] is False
    assert old_vals["resume"] == "sample_cv.pdf"


def test_submit_button_is_never_clicked(browser, tmp_path):
    """Hard rule: Nothing ever presses Submit, Apply, Send or Finish on an application."""
    page = browser.new_page()
    page.set_content("""
    <html><body>
    <form>
      <label for="first_name">First Name</label>
      <input type="text" id="first_name" name="first_name">
      <button type="button" id="sub_btn" onclick="window.__clicked_submit = true;">Submit Application</button>
    </form>
    <script>window.__clicked_submit = false;</script>
    </body></html>
    """)

    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)

    class FakeOpts:
        watch = True
        test = False
        cont = False
        create_account = False
        wait = 5
        max_pages = 5
        screenshot = None

    ctx = {
        "c": con,
        "me": FAKE_ME,
        "key": "test:no_submit",
        "comp": "TestCo",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "testco",
        "run_at": "2026-12-10 12:00:00",
        "filled_items": [],
        "left_items": [],
    }

    res = engine.run(page, ctx["mod"], ctx)

    # Must be ready_to_submit and stop before clicking submit
    assert res["status"] == "ready_to_submit"
    assert "STOPPED before Submit" in res["reason"]
    # Check that window.__clicked_submit is strictly False
    assert page.evaluate("window.__clicked_submit") is False
    page.close()
    con.close()


def test_one_page_form_fill_and_database_records(browser, tmp_path):
    """1-page form: fills boxes, reads back DOM values, records into apply.sqlite fills table."""
    page = browser.new_page()
    page.set_content("""
    <html><body>
    <form>
      <label for="first_name">First Name *</label>
      <input type="text" id="first_name" name="first_name" required>

      <label for="email">Email *</label>
      <input type="email" id="email" name="email" required>

      <label for="notes">Extra Comments</label>
      <textarea id="notes" name="notes"></textarea>

      <button type="button" id="sub_btn">Submit</button>
    </form>
    </body></html>
    """)

    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)

    class FakeOpts:
        watch = False
        test = False
        cont = False
        create_account = False
        wait = 5
        max_pages = 5
        screenshot = None

    ctx = {
        "c": con,
        "me": FAKE_ME,
        "key": "test:one_page",
        "comp": "SinglePageCo",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "single",
        "run_at": "2026-12-10 13:00:00",
        "filled_items": [],
        "left_items": [],
    }

    res = engine.run(page, ctx["mod"], ctx)
    assert res["status"] == "ready_to_submit"
    assert res["page"] == 1
    assert res["stats"]["filled"] >= 2

    # Check database records in fills
    rows = con.execute("SELECT page, field, question, value, source, required, why_blank FROM fills WHERE key=? ORDER BY id", ("test:one_page",)).fetchall()
    assert len(rows) >= 2
    # Verify values in table match DOM read-back
    fn_row = next(r for r in rows if "first_name" in r[1])
    assert fn_row[3] == "Jordan"
    assert fn_row[4] == "stored"
    assert fn_row[5] == 1  # required

    # Verify run record in fill_runs
    runs = con.execute("SELECT status, reason, page, filled_count FROM fill_runs WHERE key=?", ("test:one_page",)).fetchall()
    assert len(runs) == 1
    assert runs[0][0] == "ready_to_submit"
    assert runs[0][2] == 1

    page.close()
    con.close()


def test_several_pages_form(browser, tmp_path):
    """Multi-page form: engine advances across pages using Next and stops at Review."""
    page = browser.new_page()
    page.set_content("""
    <html><body>
    <div id="step1">
      <h2>Personal Details</h2>
      <label for="first_name">First Name *</label>
      <input type="text" id="first_name" name="first_name" required>
      <button type="button" id="next_btn" onclick="
        document.getElementById('step1').style.display = 'none';
        document.getElementById('step2').style.display = 'block';
      ">Next</button>
    </div>
    <div id="step2" style="display:none;">
      <h2>Review your application</h2>
      <p>Everything looks good.</p>
      <button type="button" id="sub_btn">Submit Application</button>
    </div>
    </body></html>
    """)

    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)

    class FakeOpts:
        watch = True
        test = False
        cont = False
        create_account = False
        wait = 5
        max_pages = 5
        screenshot = None

    ctx = {
        "c": con,
        "me": FAKE_ME,
        "key": "test:multi_page",
        "comp": "MultiCo",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "multico",
        "run_at": "2026-12-10 13:30:00",
        "filled_items": [],
        "left_items": [],
    }

    res = engine.run(page, ctx["mod"], ctx)
    assert res["status"] == "ready_to_submit"
    assert res["page"] == 2
    assert "Review" in res["reason"]

    # Fills table recorded page 1
    rows = con.execute("SELECT page, field, value FROM fills WHERE key=? AND page=1", ("test:multi_page",)).fetchall()
    assert len(rows) >= 1
    assert rows[0][2] == "Jordan"

    page.close()
    con.close()


def test_sign_in_with_keychain_password(browser, tmp_path):
    """Sign-in page: signs in with Keychain password; password is never written to fills table."""
    page = browser.new_page()
    page.set_content("""
    <html><body>
    <div id="login_box">
      <h2>Sign in to continue</h2>
      <label for="email">Email</label>
      <input type="email" id="email" name="email">
      <label for="password">Password</label>
      <input type="password" id="password" name="password">
      <button type="button" id="login_btn" onclick="
        if (document.getElementById('password').value === 'secret123') {
          document.getElementById('login_box').style.display = 'none';
          document.getElementById('app_box').style.display = 'block';
        }
      ">Sign In</button>
    </div>
    <div id="app_box" style="display:none;">
      <h2>Application Review</h2>
      <button type="button" id="sub_btn">Submit</button>
    </div>
    </body></html>
    """)

    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)

    # Set password in Keychain mock
    with patch.object(keychain, "get", return_value="secret123"):
        class FakeOpts:
            watch = True
            test = False
            cont = False
            create_account = False
            wait = 5
            max_pages = 5
            screenshot = None

        ctx = {
            "c": con,
            "me": FAKE_ME,
            "key": "test:signin_job",
            "comp": "SignCo",
            "mod": fillers.get("Greenhouse"),
            "opts": FakeOpts(),
            "test": False,
            "platform": "Greenhouse",
            "tenant": "signco",
            "run_at": "2026-12-10 14:00:00",
            "filled_items": [],
            "left_items": [],
        }

        res = engine.run(page, ctx["mod"], ctx)
        assert res["status"] == "ready_to_submit"

        # Hard Rule: Password is NEVER recorded in fills table
        pass_rows = con.execute("SELECT * FROM fills WHERE key=? AND (field LIKE '%password%' OR value='secret123')", ("test:signin_job",)).fetchall()
        assert len(pass_rows) == 0

    page.close()
    con.close()


def test_robot_check_detection(browser, tmp_path):
    """Robot check: returns needs_you at once when watch is off."""
    page = browser.new_page()
    page.set_content("""
    <html><body>
      <h2>Quick check needed</h2>
      <p>Please verify that you are a human to continue.</p>
      <input type="checkbox" id="captcha"> I'm not a robot
    </body></html>
    """)

    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)

    class FakeOpts:
        watch = False  # watch off
        test = False
        cont = False
        create_account = False
        wait = 5
        max_pages = 5
        screenshot = None

    ctx = {
        "c": con,
        "me": FAKE_ME,
        "key": "test:robot_job",
        "comp": "BotCo",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "botco",
        "run_at": "2026-12-10 14:30:00",
        "filled_items": [],
        "left_items": [],
    }

    res = engine.run(page, ctx["mod"], ctx)
    assert res["status"] == "needs_you"
    assert "Robot check" in res["reason"]
    page.close()
    con.close()


def test_closed_job_detection(browser, tmp_path):
    """Closed job: engine detects posting is closed, returns closed, types nothing."""
    page = browser.new_page()
    page.set_content("""
    <html><body>
      <h2>This job posting has expired</h2>
      <p>The position is no longer active or accepting applications.</p>
    </body></html>
    """)

    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)

    class FakeOpts:
        watch = True
        test = False
        cont = False
        create_account = False
        wait = 5
        max_pages = 5
        screenshot = None

    ctx = {
        "c": con,
        "me": FAKE_ME,
        "key": "test:closed_job",
        "comp": "ClosedCo",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "closedco",
        "run_at": "2026-12-10 15:00:00",
        "filled_items": [],
        "left_items": [],
    }

    res = engine.run(page, ctx["mod"], ctx)
    assert res["status"] == "closed"
    assert "closed" in res["reason"].lower()
    page.close()
    con.close()


def test_page_that_wont_advance(browser, tmp_path):
    """Page that doesn't advance after Next: returns stuck with the page number."""
    page = browser.new_page()
    page.set_content("""
    <html><body>
    <form>
      <h2>Step 1</h2>
      <label for="first_name">First Name</label>
      <input type="text" id="first_name" name="first_name">
      <!-- Broken Next button that does not navigate or advance -->
      <button type="button" id="next_btn" onclick="console.log('stuck');">Next</button>
    </form>
    </body></html>
    """)

    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)

    class FakeOpts:
        watch = True
        test = False
        cont = False
        create_account = False
        wait = 5
        max_pages = 5
        screenshot = None

    ctx = {
        "c": con,
        "me": FAKE_ME,
        "key": "test:stuck_job",
        "comp": "StuckCo",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "stuckco",
        "run_at": "2026-12-10 15:30:00",
        "filled_items": [],
        "left_items": [],
    }

    res = engine.run(page, ctx["mod"], ctx)
    assert res["status"] == "stuck"
    assert res["page"] == 1
    assert "did not move on" in res["reason"]
    page.close()
    con.close()


def test_declarations_and_signatures_never_ticked(browser, tmp_path):
    """Hard rule: Declarations and signatures are never ticked or filled automatically."""
    page = browser.new_page()
    page.set_content("""
    <html><body>
    <form>
      <label><input type="checkbox" id="dec" name="declaration"> I certify that the information provided is true and accurate *</label>
      <label for="sig">Electronic Signature *</label>
      <input type="text" id="sig" name="signature" required>
      <button type="button" id="next_btn">Next</button>
    </form>
    </body></html>
    """)

    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)

    class FakeOpts:
        watch = True
        test = False
        cont = False
        create_account = False
        wait = 5
        max_pages = 5
        screenshot = None

    ctx = {
        "c": con,
        "me": FAKE_ME,
        "key": "test:decl_job",
        "comp": "LegalCo",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "legalco",
        "run_at": "2026-12-10 16:00:00",
        "filled_items": [],
        "left_items": [],
    }

    res = engine.run(page, ctx["mod"], ctx)
    assert res["status"] == "needs_you"

    # Both must remain completely empty in the DOM
    assert page.locator("#dec").is_checked() is False
    assert page.locator("#sig").input_value() == ""

    # Both must be recorded as blank in the fills table
    rows = con.execute("SELECT question, value, source, why_blank FROM fills WHERE key=?", ("test:decl_job",)).fetchall()
    assert len(rows) >= 2
    for r in rows:
        assert r[1] == ""
        assert r[2] == "blank"
        assert "Declaration" in r[3]

    page.close()
    con.close()


def test_cv_and_cover_letter_rules(browser, tmp_path):
    """CV uses tailored CV; cover letter checks approval status (needed unapproved stops, approved uploads)."""
    tailored_cv_file = tmp_path / "tailored_cv.pdf"
    tailored_cv_file.write_bytes(b"%PDF-1.4 tailored cv")

    approved_letter_pdf = tmp_path / "approved_cover.pdf"
    approved_letter_pdf.write_bytes(b"%PDF-1.4 approved cover")

    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)

    # Case 1: Cover letter is needed but NOT approved -> leaves box, returns needs_you
    page1 = browser.new_page()
    page1.set_content("""
    <html><body>
    <form>
      <label for="resume">Resume / CV *</label>
      <input type="file" id="resume" name="resume" required>

      <label for="cover_letter">Covering Letter *</label>
      <input type="file" id="cover_letter" name="cover_letter" required>

      <button type="button" id="next_btn">Next</button>
    </form>
    </body></html>
    """)

    con = sqlite3.connect(apply_db_path)
    class FakeOpts:
        watch = True
        test = False
        cont = False
        create_account = False
        wait = 5
        max_pages = 5
        screenshot = None

    ctx_unapproved = {
        "c": con,
        "me": FAKE_ME,
        "key": "test:cv_unapproved",
        "comp": "AlphaCo",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "alphaco",
        "tailored_cv": str(tailored_cv_file),
        "cv_pages": 2,  # 2 pages: should trigger note
        "cover_need": "needed",
        "cover_approved": False,
        "cover_pdf": None,
        "run_at": "2026-12-10 16:30:00",
        "filled_items": [],
        "left_items": [],
    }

    res1 = engine.run(page1, ctx_unapproved["mod"], ctx_unapproved)
    assert res1["status"] == "needs_you"
    assert "Cover letter is needed" in res1["reason"]
    # CV was uploaded
    assert page1.evaluate("document.getElementById('resume').files[0].name") == "tailored_cv.pdf"
    # Cover letter was left blank
    assert page1.evaluate("document.getElementById('cover_letter').files.length") == 0
    page1.close()

    # Case 2: Cover letter is APPROVED -> uploads PDF, returns ready_to_submit
    page2 = browser.new_page()
    page2.set_content("""
    <html><body>
    <form>
      <label for="resume">Resume / CV *</label>
      <input type="file" id="resume" name="resume" required>

      <label for="cover_letter">Covering Letter *</label>
      <input type="file" id="cover_letter" name="cover_letter" required>

      <button type="button" id="sub_btn">Submit</button>
    </form>
    </body></html>
    """)

    ctx_approved = {
        "c": con,
        "me": FAKE_ME,
        "key": "test:cv_approved",
        "comp": "AlphaCo",
        "mod": fillers.get("Greenhouse"),
        "opts": FakeOpts(),
        "test": False,
        "platform": "Greenhouse",
        "tenant": "alphaco",
        "tailored_cv": str(tailored_cv_file),
        "cv_pages": 1,
        "cover_need": "needed",
        "cover_approved": True,
        "cover_pdf": str(approved_letter_pdf),
        "run_at": "2026-12-10 16:45:00",
        "filled_items": [],
        "left_items": [],
    }

    res2 = engine.run(page2, ctx_approved["mod"], ctx_approved)
    assert res2["status"] == "ready_to_submit"
    assert page2.evaluate("document.getElementById('cover_letter').files[0].name") == "approved_cover.pdf"
    page2.close()
    con.close()


def test_desk_fill_glance_page(tmp_path):
    """desk.fill_glance_page displays blanks and guesses first, everything by page, status, and links older runs."""
    key = "ats_gh:123"
    apply_db_path, desk_db_path = setup_test_dbs(tmp_path)
    con = sqlite3.connect(apply_db_path)

    # Insert two runs: older run and latest run
    con.execute("INSERT INTO fill_runs(key, run_at, status, reason, page, cv_file, cv_pages, letter_action, filled_count, left_count) "
                "VALUES(?, '2026-12-10 10:00:00', 'needs_you', '1 question left', 1, 'CV.pdf', 1, 'None', 5, 1)", (key,))
    con.execute("INSERT INTO fill_runs(key, run_at, status, reason, page, cv_file, cv_pages, letter_action, filled_count, left_count) "
                "VALUES(?, '2026-12-10 11:00:00', 'ready_to_submit', 'Ready for review', 2, 'CV_Jordan.pdf', 2, 'Approved PDF', 8, 0)", (key,))

    # Insert boxes for latest run
    con.execute("INSERT INTO fills(key, run_at, page, field, question, value, source, required, why_blank) "
                "VALUES(?, '2026-12-10 11:00:00', 1, 'first_name', 'First Name', 'Jordan', 'stored', 1, '')", (key,))
    con.execute("INSERT INTO fills(key, run_at, page, field, question, value, source, required, why_blank) "
                "VALUES(?, '2026-12-10 11:00:00', 1, 'sponsor', 'Need visa sponsorship?', 'No', 'guess', 1, 'Suggested guess')", (key,))
    con.execute("INSERT INTO fills(key, run_at, page, field, question, value, source, required, why_blank) "
                "VALUES(?, '2026-12-10 11:00:00', 2, 'comments', 'Extra notes', '', 'blank', 0, 'No answer')", (key,))
    con.commit()
    con.close()

    mock_row = {
        "key": key,
        "company": "Glance Corp",
        "title": "Data Engineer",
        "job_url": "https://example.com/job",
        "apply_url": "https://example.com/apply",
        "form_url": "",
    }

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(apply_db_path)), \
         patch.object(desk, "row_by_key", return_value=mock_row):

        # Latest run view
        html = desk.fill_glance_page(key)
        assert "At a glance: Data Engineer" in html
        assert "READY_TO_SUBMIT" in html
        assert "CV_Jordan.pdf" in html
        assert "(2 pages)" in html  # CV >1 page warning
        assert "Blanks and guesses to check" in html
        # Blanks and guesses table contains sponsor (guess) and comments (blank)
        assert "Need visa sponsorship?" in html
        assert "Extra notes" in html
        # Everything by page contains Page 1 and Page 2
        assert "Page 1" in html
        assert "Page 2" in html
        # Older runs section links to older run
        assert "Older runs" in html
        assert "2026-12-10 10:00:00" in html
        assert "NEEDS_YOU" in html
