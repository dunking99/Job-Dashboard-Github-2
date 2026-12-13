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
    for k in [key, "gh:item1", "gh:item2a", "gh:item2b", "gh:item2c", "gh:item3", "gh:item4", "gh:item5", "gh:item6", "gh:item7", "gh:item8", "gh:item9", "gh:item10", "gh:item11", "gh:item12", "gh:item13"]:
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
    for k in [key, "gh:item1", "gh:item2a", "gh:item2b", "gh:item2c", "gh:item3", "gh:item4", "gh:item5", "gh:item6", "gh:item7", "gh:item8", "gh:item9", "gh:item10", "gh:item11", "gh:item12", "gh:item13"]:
        c_desk.execute("INSERT OR REPLACE INTO queue VALUES(?, 'gh', '1', 'Dev', 'Acme', 'Bristol', 9, 'top', '', '', 'http://local/gh', 'http://local/gh', '2026-12-31', '', 'Greenhouse', 'http://local/gh')", (k,))
    c_desk.commit()
    c_desk.close()
    return str(apply_db), str(desk_db)


# ==============================================================================
# Item 1: The Desk's Greenhouse button loses the run.
# ==============================================================================
def test_item1_desk_greenhouse_does_not_lose_run(browser, tmp_path):
    """Desk's fill route must not wait at submit button, must return promptly and record the run."""
    app_db, dsk_db = setup_dbs(tmp_path, "gh:item1")

    html = """
    <html><body>
    <form id="application_form">
      <label for="first_name">First Name *</label>
      <input type="text" id="first_name" name="first_name" required>
      <button type="submit" id="submit_app">Submit application</button>
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:item1", page=page, me=FAKE_ME, watch=True, wait=600)

    # Must return immediately (not hang waiting at submit), status ready_to_submit
    assert res["status"] == "ready_to_submit"
    con = sqlite3.connect(app_db)
    runs = con.execute("SELECT status, page FROM fill_runs WHERE key='gh:item1'").fetchall()
    boxes = con.execute("SELECT field, value FROM fills WHERE key='gh:item1'").fetchall()
    con.close()
    page.close()

    assert len(runs) >= 1
    assert runs[0][0] == "ready_to_submit"
    assert len(boxes) >= 1
    assert boxes[0][1] == "Jordan"


# ==============================================================================
# Item 2: False ready_to_submit.
# ==============================================================================
def test_item2a_required_box_blank_returns_needs_you(browser, tmp_path):
    """One page, a required box with no answer, then Submit must return needs_you, not ready_to_submit."""
    app_db, dsk_db = setup_dbs(tmp_path)
    html = """
    <html><body>
    <form>
      <label for="fav_food">Favorite food *</label>
      <input type="text" id="fav_food" name="fav_food" required>
      <button type="submit">Submit application</button>
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:item2a", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    page.close()
    # On a555267, this returned ready_to_submit!
    assert res["status"] == "needs_you"
    assert "required" in res["reason"].lower()


def test_item2b_error_page_returns_error_or_stuck(browser, tmp_path):
    """A page that is only 'Something went wrong / Error 500' must return error or stuck, not ready_to_submit."""
    app_db, dsk_db = setup_dbs(tmp_path)
    html = """
    <html><head><title>500 Internal Server Error</title></head>
    <body>
      <h1>Something went wrong</h1>
      <p>Error 500: An unexpected error occurred on the server.</p>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:item2b", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    page.close()
    # On a555267, this returned ready_to_submit because fields was empty and step=1!
    assert res["status"] in ("error", "stuck")


def test_item2c_next_leading_to_error_page_returns_error(browser, tmp_path):
    """'Next' that leads to an error page must return error or stuck, not ready_to_submit."""
    app_db, dsk_db = setup_dbs(tmp_path)
    html = """
    <html><body>
    <div id="p1">
      <label for="first_name">First Name *</label>
      <input type="text" id="first_name" name="first_name" required>
      <button id="next_btn" onclick="document.getElementById('p1').style.display='none'; document.getElementById('p2').style.display='block';">Next</button>
    </div>
    <div id="p2" style="display:none;">
      <h1>Application Error</h1>
      <p>500: Something went wrong while loading the next page.</p>
    </div>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:item2c", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    page.close()
    assert res["status"] in ("error", "stuck")


# ==============================================================================
# Item 3: Location questions.
# ==============================================================================
def test_item3_relocation_is_not_city_picker(browser, tmp_path):
    """'Are you open to relocation?' must not be treated as city picker or typed into #candidate-location."""
    app_db, dsk_db = setup_dbs(tmp_path)
    con = sqlite3.connect(app_db)
    con.execute("INSERT INTO answers VALUES('*', 'are you open to relocation', 'Yes', '2026-12-10')")
    con.commit()
    con.close()

    html = """
    <html><body>
    <form>
      <label for="candidate-location">Location (City) *</label>
      <div class="select__control">
        <input type="text" id="candidate-location" name="location"
               onfocus="document.querySelectorAll('.select__option').forEach(e => e.style.display='block');">
        <div id="react-select-candidate-location-option-0" class="select__option" style="display:none;"
             onclick="document.getElementById('candidate-location').value='Bristol, United Kingdom'; const sv = document.createElement('div'); sv.className='select__single-value'; sv.innerText='Bristol, United Kingdom'; this.parentElement.appendChild(sv); this.style.display='none';">Bristol, United Kingdom</div>
      </div>

      <label for="relocation">Are you open to relocation? *</label>
      <select id="relocation" name="relocation" required>
        <option value="">Select...</option>
        <option value="Yes">Yes</option>
        <option value="No">No</option>
      </select>
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:item3", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    reloc_val = page.locator("#relocation").input_value()
    loc_val = page.locator("#candidate-location").input_value()
    page.close()

    # On a555267, relocation triggered the city picker hook and remained unanswered ("")
    assert reloc_val == "Yes"
    assert loc_val == "Bristol, United Kingdom"


# ==============================================================================
# Item 4: Invented answer.
# ==============================================================================
def test_item4_no_city_in_profile_does_not_invent_london(browser, tmp_path):
    """With no city in the profile, the hook must leave it blank, never invent 'London'."""
    app_db, dsk_db = setup_dbs(tmp_path)
    html = """
    <html><body>
    <form>
      <label for="candidate-location">Location (City)</label>
      <div class="select__control">
        <input type="text" id="candidate-location" name="location"
               onfocus="document.querySelectorAll('.select__option').forEach(e => e.style.display='block');">
        <div id="react-select-candidate-location-option-0" class="select__option" style="display:none;"
             onclick="document.getElementById('candidate-location').value='London, United Kingdom'; const sv = document.createElement('div'); sv.className='select__single-value'; sv.innerText='London, United Kingdom'; this.parentElement.appendChild(sv); this.style.display='none';">London, United Kingdom</div>
      </div>
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    me_no_city = {
        "first_name": "Jordan",
        "last_name": "Rivers",
        "email": "jordan.rivers@example.com",
        # no city or location
    }

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:item4", page=page, me=me_no_city, watch=False, platform="Greenhouse")

    loc_val = page.locator("#candidate-location").input_value()
    loc_disp = page.locator(".select__single-value").inner_text() if page.locator(".select__single-value").count() else ""
    page.close()

    # On a555267, this picked London!
    assert loc_val == ""
    assert loc_disp == ""
    assert any("location" in l["field"].lower() or "location" in l["question"].lower() for l in res.left)


# ==============================================================================
# Item 5: Wrong file uploaded.
# ==============================================================================
def test_item5_cv_uploaded_only_to_cv_or_resume(browser, tmp_path):
    """CV is uploaded only to boxes asking for CV/resume. Academic transcript and passport stay blank."""
    app_db, dsk_db = setup_dbs(tmp_path)
    cv_file = tmp_path / "my_cv.pdf"
    cv_file.write_bytes(b"%PDF-1.4 dummy cv")

    html = """
    <html><body>
    <form>
      <label for="resume">Resume / CV *</label>
      <input type="file" id="resume" name="resume">

      <label for="transcript">Academic transcript</label>
      <input type="file" id="transcript" name="transcript">

      <label for="passport">Passport or visa copy</label>
      <input type="file" id="passport" name="passport">
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    me = dict(FAKE_ME, cv_file=str(cv_file))

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)), \
         patch.object(desk, "cv_build", return_value={"pdf_path": str(cv_file), "pages": 1}):
        res = apply.fill_job(key="gh:item5", page=page, me=me, watch=False, platform="Greenhouse")

    cv_uploaded = page.evaluate("document.getElementById('resume').files.length > 0 ? document.getElementById('resume').files[0].name : ''")
    trans_uploaded = page.evaluate("document.getElementById('transcript').files.length > 0 ? document.getElementById('transcript').files[0].name : ''")
    pass_uploaded = page.evaluate("document.getElementById('passport').files.length > 0 ? document.getElementById('passport').files[0].name : ''")
    page.close()

    assert cv_uploaded == "my_cv.pdf"
    # On a555267, transcript and passport both got my_cv.pdf uploaded!
    assert trans_uploaded == ""
    assert pass_uploaded == ""
    assert any("transcript" in l["question"].lower() for l in res.left)
    assert any("passport" in l["question"].lower() for l in res.left)


# ==============================================================================
# Item 6: Searchable drop-down regression.
# ==============================================================================
def test_item6_searchable_dropdown_parity_and_synonym(browser, tmp_path):
    """Searchable drop-down: Answer 'Female', options 'Man / Woman / Decline to self-identify'. Old and new both choose Woman."""
    app_db, dsk_db = setup_dbs(tmp_path)

    # Real React-Select behavior: after clicking option, text shows in .select__single-value and input.value is empty
    html = """
    <html><body>
    <form>
      <label for="gender">Gender *</label>
      <div class="select__control" id="gender_control">
        <input type="text" id="gender" name="gender" autocomplete="off" role="combobox"
               onfocus="document.querySelectorAll('.select__option').forEach(e => e.style.display='block');">
        <div id="react-select-gender-option-0" class="select__option" style="display:none;"
             onclick="const sv = document.createElement('div'); sv.className='select__single-value'; sv.innerText='Man'; document.getElementById('gender_control').appendChild(sv); document.getElementById('gender').value=''; document.querySelectorAll('.select__option').forEach(e => e.style.display='none');">Man</div>
        <div id="react-select-gender-option-1" class="select__option" style="display:none;"
             onclick="const sv = document.createElement('div'); sv.className='select__single-value'; sv.innerText='Woman'; document.getElementById('gender_control').appendChild(sv); document.getElementById('gender').value=''; document.querySelectorAll('.select__option').forEach(e => e.style.display='none');">Woman</div>
        <div id="react-select-gender-option-2" class="select__option" style="display:none;"
             onclick="const sv = document.createElement('div'); sv.className='select__single-value'; sv.innerText='Decline to self-identify'; document.getElementById('gender_control').appendChild(sv); document.getElementById('gender').value=''; document.querySelectorAll('.select__option').forEach(e => e.style.display='none');">Decline to self-identify</div>
      </div>
    </form>
    </body></html>
    """
    # 1. Old code gh_fill_one
    page_old = browser.new_page()
    page_old.set_content(html)
    old_ok = apply.gh_fill_one(page_old, "gender", "choice", "Female", ["Man", "Woman", "Decline to self-identify"])
    old_val = page_old.locator(".select__single-value").inner_text() if page_old.locator(".select__single-value").count() else ""
    page_old.close()

    assert old_ok is True
    assert old_val == "Woman"

    # 2. New engine fill_job
    con = sqlite3.connect(app_db)
    con.execute("INSERT OR REPLACE INTO questions VALUES('gh:item6', 1, 'gender', 'Gender', 'choice', 1, '[\"Man\", \"Woman\", \"Decline to self-identify\"]', NULL)")
    con.commit()
    con.close()

    page_new = browser.new_page()
    page_new.set_content(html)

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:item6", page=page_new, me=FAKE_ME, watch=False, platform="Greenhouse")

    new_val = page_new.locator(".select__single-value").inner_text() if page_new.locator(".select__single-value").count() else ""
    page_new.close()

    # On a555267, the new code left it blank!
    assert new_val == "Woman"
    assert new_val == old_val


# ==============================================================================
# Item 7: The record must match the page.
# ==============================================================================
def test_item7_record_matches_page_values_and_tags(browser, tmp_path):
    """Chosen drop-down is recorded with shown text, discarded value is recorded blank, hooks tagged accurately."""
    app_db, dsk_db = setup_dbs(tmp_path)
    con = sqlite3.connect(app_db)
    con.execute("INSERT OR REPLACE INTO questions VALUES('gh:item7', 1, 'gender', 'Gender', 'choice', 1, '[\"Man\", \"Woman\", \"Decline to self-identify\"]', NULL)")
    con.execute("INSERT OR REPLACE INTO answers VALUES('*', 'gender', 'Woman', '2026-12-10')")
    con.execute("INSERT OR REPLACE INTO answers VALUES('*', 'discard test', 'ThrowAway', '2026-12-10')")
    con.commit()
    con.close()

    html = """
    <html><body>
    <form>
      <!-- Dropdown whose text is in single-value and input is empty -->
      <label for="gender">Gender</label>
      <div class="select__control" id="gender_control">
        <input type="text" id="gender" name="gender" role="combobox"
               onfocus="document.querySelectorAll('.select__option').forEach(e => e.style.display='block');">
        <div id="react-select-gender-option-1" class="select__option" style="display:none;"
             onclick="const sv = document.createElement('div'); sv.className='select__single-value'; sv.innerText='Woman'; document.getElementById('gender_control').appendChild(sv); document.getElementById('gender').value=''; document.querySelectorAll('.select__option').forEach(e => e.style.display='none');">Woman</div>
      </div>

      <!-- Box that throws value away immediately -->
      <label for="discard">Discard test</label>
      <input type="text" id="discard" name="discard" oninput="this.value=''">
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    me_no_gender = dict(FAKE_ME)
    me_no_gender.pop("gender", None)

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:item7", page=page, me=me_no_gender, watch=False, platform="Greenhouse")

    page.close()

    con = sqlite3.connect(app_db)
    gender_box = con.execute("SELECT value, source FROM fills WHERE key='gh:item7' AND field='gender'").fetchone()
    discard_box = con.execute("SELECT value, source FROM fills WHERE key='gh:item7' AND field='discard'").fetchone()
    con.close()

    # Drop-down must be recorded as "Woman" (not empty string "")
    assert gender_box[0] == "Woman"
    # Tag from answers table must be "past", not blindly "stored"
    assert gender_box[1] == "past"

    # Discarded box must be recorded as "" / "blank" (not "ThrowAway")
    assert discard_box[0] == ""
    assert discard_box[1] == "blank"


# ==============================================================================
# Item 8: Crashes.
# ==============================================================================
def test_item8_next_covered_by_overlay_returns_error(browser, tmp_path):
    """If Next is covered by an overlay, fill_job must return error with reason and screenshot, not raise."""
    app_db, dsk_db = setup_dbs(tmp_path)
    html = """
    <html><body>
    <div>
      <label for="first_name">First Name</label>
      <input type="text" id="first_name" name="first_name" value="Jordan">
      <button id="next_btn" onclick="alert('clicked')">Next</button>
      <div id="overlay" style="position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.8);z-index:9999;"
           onclick="event.stopPropagation();">Overlay blocking click</div>
    </div>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:item8", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    page.close()
    assert res.status == "error"
    assert "error" in res.reason.lower() or "could not advance" in res.reason.lower()


# ==============================================================================
# Item 9: "Apply now" gets clicked.
# ==============================================================================
def test_item9_apply_now_not_clicked_if_boxes_exist(browser, tmp_path):
    """greenhouse.start must click nothing if the page already has form boxes, even without #first_name."""
    app_db, dsk_db = setup_dbs(tmp_path)
    html = """
    <html><body>
    <form id="my_form">
      <label for="email_addr">Email address</label>
      <input type="email" id="email_addr" name="email">
      <button type="button" id="apply_btn" onclick="document.body.setAttribute('data-clicked', 'yes');">Apply now</button>
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    ctx = {"page": page}
    greenhouse.start(page, ctx)
    page.wait_for_timeout(500)

    # On a555267, greenhouse.start clicked "Apply now" because #first_name was missing!
    assert page.locator("body[data-clicked='yes']").count() == 0
    page.close()


# ==============================================================================
# Item 10: Required cover letter box.
# ==============================================================================
def test_item10_form_required_cover_letter_counts_as_required(browser, tmp_path):
    """If the form marks cover letter required, it counts as required even when cover_need is 'none'."""
    app_db, dsk_db = setup_dbs(tmp_path)
    html = """
    <html><body>
    <form>
      <label for="cl">Cover Letter *</label>
      <input type="file" id="cl" name="cover_letter" required>
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    # Unapproved cover letter and cover_need = "none"
    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)), \
         patch("cover_letter.cover_need", return_value=("none", "no cover needed")):
        res = apply.fill_job(key="gh:item10", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    page.close()

    # On a555267, this was treated as optional (req=0, left as optional)
    assert res.stats["req_left"] == 1
    assert res.status == "needs_you"


# ==============================================================================
# Item 11: CV problems are swallowed.
# ==============================================================================
def test_item11_cv_build_failure_is_reported(browser, tmp_path):
    """If the tailored CV cannot be built, the result must report the problem."""
    app_db, dsk_db = setup_dbs(tmp_path)
    html = """
    <html><body>
    <form>
      <label for="cv">Resume/CV</label>
      <input type="file" id="cv" name="resume">
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    def failing_cv_build(key, pdf):
        raise RuntimeError("Typst compilation failed: missing fonts")

    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)), \
         patch.object(desk, "cv_build", side_effect=failing_cv_build):
        res = apply.fill_job(key="gh:item11", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    page.close()
    # On a555267, the exception was caught with pass and res.cv was "None"
    assert "error" in res.cv.lower() or "failed" in res.cv.lower() or "missing fonts" in res.cv


# ==============================================================================
# Item 12: Remove /tmp/chromium --no-sandbox fallback.
# ==============================================================================
def test_item12_no_sandbox_fallback_removed():
    """Calling fill_job without page must not launch /tmp/chromium fallback, returns clean error."""
    # When connecting to a closed port, must return error immediately without launching /tmp/chromium
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=1) as pool:
        res = pool.submit(apply.fill_job, url="http://local/gh", platform="Greenhouse", cdp="http://127.0.0.1:9999", watch=False).result()
    assert res["status"] == "error"
    assert "9999" in res["reason"]


# ==============================================================================
# Item 13: Re-run with approved/updated cover letter.
# ==============================================================================
def test_item13_rerun_fills_approved_cover_letter(browser, tmp_path):
    """If a letter is approved after page was passed/stopped, a re-run fills the new one in."""
    import cover_letter
    app_db, dsk_db = setup_dbs(tmp_path, "gh:item13")
    cov_pdf = tmp_path / "approved_letter.pdf"
    cov_pdf.write_bytes(b"%PDF-1.4 dummy letter")

    html = """
    <html><body>
    <form id="form_p1">
      <label for="first_name">First Name *</label>
      <input type="text" id="first_name" name="first_name" required>

      <label for="cover">Cover Letter *</label>
      <input type="file" id="cover" name="cover_letter" required>

      <button id="next_btn" type="submit">Submit</button>
    </form>
    </body></html>
    """
    page = browser.new_page()
    page.set_content(html)

    # Run 1: Needed but unapproved -> stops with needs_you
    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)), \
         patch.object(cover_letter, "cover_need", return_value=("needed", "company asks for it")):
        res1 = apply.fill_job(key="gh:item13", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    assert res1["status"] == "needs_you"
    assert page.evaluate("document.getElementById('cover').files.length") == 0

    # User approves letter in Desk
    c_desk = sqlite3.connect(dsk_db)
    cover_text = "Dear Hiring Manager, please find my application enclosed."
    desk.set_draft(c_desk, "gh:item13", "cover", "Cover letter", cover_text)
    cover_letter.approve_letter(c_desk, "gh:item13", cover_text)
    c_desk.commit()
    c_desk.close()

    # Run 2: Letter is now approved -> re-run fills the letter
    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)), \
         patch.object(cover_letter, "cover_need", return_value=("needed", "company asks for it")), \
         patch.object(cover_letter, "letter_pdf", return_value=str(cov_pdf)):
        res2 = apply.fill_job(key="gh:item13", page=page, me=FAKE_ME, watch=False, platform="Greenhouse")

    uploaded = page.evaluate("document.getElementById('cover').files.length > 0 ? document.getElementById('cover').files[0].name : ''")
    page.close()

    assert uploaded == "approved_letter.pdf"
    assert res2["status"] == "ready_to_submit"
    assert res2.status == "ready_to_submit"
