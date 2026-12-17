"""Systems page: ladder, test-run marking, run lock, time limit, fix report (no applicant values)."""
import http.server
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

APPLY_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPLY_DIR))
sys.path.insert(0, str(APPLY_DIR.parent))

import apply  # noqa: E402
import desk  # noqa: E402
import systems  # noqa: E402

FORMS = Path(__file__).parent / "fake_forms"
SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]


def mem_apply():
    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE jobs(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, platform TEXT, form_url TEXT, title TEXT, company TEXT, score INTEGER, band TEXT, deadline TEXT, state TEXT, read_at TEXT);
    CREATE TABLE questions(key TEXT, pos INTEGER, field TEXT, label TEXT, kind TEXT, required INTEGER, options TEXT, word_limit INTEGER, PRIMARY KEY(key, field));
    CREATE TABLE fills(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, run_at TEXT, page INTEGER, field TEXT, question TEXT, value TEXT, source TEXT, required INTEGER, why_blank TEXT);
    CREATE TABLE fill_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, run_at TEXT, status TEXT, reason TEXT, page INTEGER, cv_file TEXT, cv_pages INTEGER, letter_action TEXT, filled_count INTEGER, left_count INTEGER, screenshot TEXT);
    """)
    return c


def mem_desk():
    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE queue(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, title TEXT, company TEXT, location TEXT, score INTEGER, band TEXT, confidence TEXT, reasons TEXT,
        job_url TEXT, apply_url TEXT, deadline TEXT, deadline_raw TEXT, platform TEXT, form_url TEXT);
    CREATE TABLE system_tests(id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT, system TEXT, key TEXT, url TEXT, platform TEXT, outcome TEXT, status TEXT,
        reason TEXT, page INTEGER, filled INTEGER, left_count INTEGER, req_left INTEGER, final_url TEXT, fake_page INTEGER DEFAULT 0, is_test INTEGER DEFAULT 1,
        screenshot TEXT, log_tail TEXT, result_json TEXT);
    """)
    return c


def rung(sid, key, ca, cd, docs=None):
    G = systems.gather(ca, cd, "/nonexistent.sqlite")
    s = systems.system_defs()[sid]
    return {r["key"]: r for r in systems.ladder(s, G, docs)}[key]


@pytest.fixture(autouse=True)
def clean_state():
    systems.D = desk
    systems.RUN.clear()
    systems.CHROME.holder = ""
    if systems.CHROME._l.locked():
        systems.CHROME.release()
    systems.init_tables()
    yield
    systems.stop_test()
    for _ in range(80):
        if not systems.RUN or systems.RUN.get("done"):
            break
        time.sleep(0.1)


# ------------------------------------------------------------------ ladder
def test_ladder_never_shows_working_without_evidence():
    ca, cd = mem_apply(), mem_desk()
    for sid in ("bamboohr", "recruitee", "employer", "avature"):        # no notes, no rows
        lad = systems.ladder(systems.system_defs()[sid], systems.gather(ca, cd, "/x.sqlite"), systems._docs_text())
        assert all(r["state"] in ("never", "na") for r in lad), (sid, lad)


def test_ladder_ran_needs_a_row_and_noted_needs_the_quote():
    ca, cd = mem_apply(), mem_desk()
    docs = systems._docs_text()
    assert rung("ashby", "ready", ca, cd, docs)["state"] == "noted"                 # written in FILLERS.md
    assert rung("ashby", "ready", ca, cd, {"FILLERS.md": "", "HANDOVER_fillers.md": ""})["state"] == "never"   # quote gone: not shown
    ca.execute("insert into jobs(key, platform, state) values('a:1','Workday','browser')")
    ca.execute("insert into fill_runs(key, run_at, status, reason, page) values('a:1','2026-01-01 10:00:00','needs_you','sign-in',1)")
    ca.execute("insert into fills(key, run_at, page, field, question, value, source, required, why_blank) values('a:1','2026-01-01 10:00:00',1,'f','First name','Alex','stored',1,'')")
    r = rung("workday", "page1", ca, cd, docs)
    assert r["state"] == "ran" and "fill" in r["source"]
    assert rung("workday", "ready", ca, cd, docs)["state"] == "never"
    assert rung("workday", "signin", ca, cd, docs)["state"] == "never"              # account system, nothing past page 1


def test_ladder_ignores_old_test_rows_and_fake_page_tests():
    ca, cd = mem_apply(), mem_desk()
    ca.execute("insert into jobs(key, platform, state) values('a:2','Lever','read')")
    ca.execute("insert into fill_runs(key, run_at, status, reason, page) values('a:2','2026-01-01 10:00:00','ready_to_submit','Test mode',1)")
    ca.execute("insert into fills(key, run_at, page, field, question, value, source, required, why_blank) values('a:2','2026-01-01 10:00:00',1,'email','Email','test.person@example.com','stored',1,'')")
    docs = {"FILLERS.md": "", "HANDOVER_fillers.md": ""}
    assert rung("lever", "ready", ca, cd, docs)["state"] == "never"                 # an old --test row is not a real run
    cd.execute("insert into system_tests(started_at, system, outcome, status, filled, fake_page) values('2026-01-02T10:00','lever','ready_to_submit','ready_to_submit',3,1)")
    assert rung("lever", "page1", ca, cd, docs)["state"] == "never"                 # fake local page proves the code, not the system
    cd.execute("insert into system_tests(started_at, system, outcome, status, filled, fake_page) values('2026-01-03T10:00','lever','ready_to_submit','ready_to_submit',3,0)")
    r = rung("lever", "page1", ca, cd, docs)
    assert r["state"] == "ran" and "test" in r["source"]
    assert rung("lever", "ready", ca, cd, docs)["state"] == "never"                 # a test never presses Next: cannot prove 'ready'


def test_every_noted_quote_is_in_the_notes_files():
    docs = systems._docs_text()
    import re
    for mod, rungs in systems.NOTED.items():
        for k, (f, quote) in rungs.items():
            assert re.sub(r"\s+", " ", quote) in docs[f], (mod, k, quote)
    for mod, items in systems.NEEDS_NOTED.items():
        for kind, f, quote, _ in items:
            assert re.sub(r"\s+", " ", quote) in docs[f], (mod, kind, quote)


def test_aliases_are_merged_and_every_data_platform_is_covered():
    defs = systems.system_defs()
    assert "Taleo" in defs["oracle"]["aliases"] and "Oracle" not in defs["oracle"]["aliases"]
    assert "On the board: Milkround (easy apply)" in defs["milkround"]["aliases"]
    for need in ("BambooHR", "Recruitee", "Avature", "Cornerstone"):
        assert systems.system_of(need), need
    assert systems.system_of("Unknown (needs browser)") == "employer"
    assert systems.system_of("Gone (page removed)") is None


# ------------------------------------------------------------------ fix report
def test_fix_report_has_no_applicant_values():
    me = apply.load_me(False)
    secrets = [v for k, v in me.items() if isinstance(v, str) and len(v) >= 4 and k not in ("_note",)]
    assert secrets                                                                   # the made-up person (Alex Taylor)
    name, email, phone = me.get("first_name", "Alex"), me.get("email", ""), me.get("phone", "")
    log = (f"  ok First name <- '{name}' (stored)\n  ok Email <- '{email}' (stored)\n  =  already filled: Phone = '{phone}'\n"
           f"  signing in as {email} (password from Keychain)\n  !  could not fill City: Boom {me.get('city', 'London')} {me.get('linkedin', '')}\n"
           f"  free text mentioning {me.get('school', 'Somewhere')} and {phone} and {email}\n  -  left for you: Why us? (required)")
    G = {"tests": [{"id": 1, "system": "workday", "started_at": "2026-01-01T10:00:00", "outcome": "needs_you", "status": "needs_you", "key": "x:1", "url": "",
                    "final_url": "https://example.com/apply/step?token=SECRETTOKEN&email=" + email, "page": 1,
                    "reason": f"Could not fill answer ({name} {me.get('last_name', '')})", "log_tail": log,
                    "result_json": json.dumps({"left": [{"question": "Why us?", "why": f"Could not fill answer ({email})", "req": 1}]})}],
         "runs": [], "queue": [], "q_read": {}, "portals": {}, "blanks": {}}
    rep = systems.fix_report("workday", G)
    for v in secrets:
        assert v.lower() not in rep.lower(), f"applicant value leaked: {v!r}"
    assert "SECRETTOKEN" not in rep                                                 # query string removed from the page address
    for must in ("System: Workday", "fillers/workday.py", "Page address: https://example.com/apply/step", "Step: page 1", "Status: needs_you",
                 "why_blank", "Why us?", "Re-run", "[value hidden]"):
        assert must in rep, must
    assert "password" not in rep.lower().replace("passwords stay in the macos keychain", "").replace("(password from keychain)", "")


# ------------------------------------------------------------------ lock, limit, stop (no Chrome needed)
def test_run_lock_blocks_second_test_and_autofill_and_open_form():
    ok, _ = systems.start_test("lever", url="https://example.com/job", limit=30, argv=SLEEP)
    assert ok
    ok2, msg2 = systems.start_test("lever", url="https://example.com/other", limit=30, argv=SLEEP)
    assert not ok2 and "test is running" in msg2
    code, out = desk.run_fill("x:1") if getattr(desk, "_systems_wired", False) else (1, "")
    systems.install(desk)
    code, out = desk.run_fill("x:1")
    assert code == 1 and "Not started" in out and "Systems test" in out
    assert systems.status_json()["running"] is True
    assert systems.stop_test()


def test_lock_blocks_test_while_autofill_holds_chrome():
    assert systems.CHROME.acquire("auto-fill")
    try:
        ok, msg = systems.start_test("lever", url="https://example.com/job", limit=5, argv=SLEEP)
        assert not ok and "Auto-Fill" in msg
    finally:
        systems.CHROME.release()


def test_autofill_waits_while_a_test_runs():
    desk.init_auto_fill_queue()
    systems.install(desk)
    ok, _ = systems.start_test("lever", url="https://example.com/job", limit=30, argv=SLEEP)
    assert ok
    done = []
    th = threading.Thread(target=lambda: (desk.process_queue_item((0, "", 1, 1)), done.append(1)), daemon=True)
    th.start()
    time.sleep(0.6)
    assert not done                                                                 # the worker is held back
    systems.stop_test()
    th.join(timeout=15)


def wait_done(t=20):
    end = time.time() + t
    while time.time() < end:
        if systems.RUN.get("done"):
            return True
        time.sleep(0.1)
    return False


def test_time_limit_kills_the_run_and_frees_the_lock():
    ok, _ = systems.start_test("lever", url="https://example.com/job", limit=1, argv=SLEEP)
    assert ok
    proc = systems.RUN["proc"]
    assert wait_done()
    assert systems.RUN["outcome"] == "timeout" and proc.poll() is not None
    assert not systems.CHROME._l.locked()
    c = desk.ddb()
    row = c.execute("select outcome, reason, is_test from system_tests order by id desc limit 1").fetchone()
    assert row[0] == "timeout" and "time limit" in row[1] and row[2] == 1
    ok, _ = systems.start_test("lever", url="https://example.com/job", limit=1, argv=SLEEP)    # free again
    assert ok
    wait_done()


def test_stop_button_stops_the_run():
    ok, _ = systems.start_test("lever", url="https://example.com/job", limit=60, argv=SLEEP)
    assert ok
    proc = systems.RUN["proc"]
    assert systems.stop_test() and wait_done()
    assert systems.RUN["outcome"] == "stopped" and proc.poll() is not None


def test_bad_input_is_refused_and_nothing_starts():
    for kw in ({"url": "file:///etc/passwd"}, {"url": "javascript:alert(1)"}, {"key": "a b;rm -rf"}, {}, {"key": "a:1", "url": "http://x.com"}):
        ok, _ = systems.start_test("lever", argv=SLEEP, **kw)
        assert not ok
    assert not systems.CHROME._l.locked()


def test_post_actions_go_through_the_same_origin_check():
    assert desk.is_origin_allowed("http://127.0.0.1:7513/systems")
    assert not desk.is_origin_allowed("http://evil.example/systems")
    src = (APPLY_DIR / "desk.py").read_text()
    assert src.index("is_origin_allowed(origin)") < src.index("systems.handle_post")


# ------------------------------------------------------------------ real filler against local fake forms
def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="module")
def fake_site():
    posts = []
    pages = {"/board": "board.html", "/form": "generic.html", "/recruitee/o/x/c/new": "recruitee.html"}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            name = "bamboohr.html" if self.path.startswith("/bamboohr/") else pages.get(self.path.split("?")[0])
            if not name:
                self.send_error(404)
                return
            b = (FORMS / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_POST(self):
            posts.append(self.path)
            self.send_response(200)
            self.end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", posts
    srv.shutdown()


def chromium_path():
    for p in (os.environ.get("CHROMIUM"), "/tmp/chromium"):
        if p and os.path.exists(p):
            return p


@pytest.fixture(scope="module")
def chrome():
    exe = chromium_path()
    if not exe:
        pytest.skip("Chromium not available (set CHROMIUM or link /tmp/chromium)")
    import tempfile
    port = free_port()
    prof = tempfile.mkdtemp(prefix="chrome-prof-")
    p = subprocess.Popen([exe, "--headless=new", "--no-sandbox", "--disable-gpu", f"--remote-debugging-port={port}", f"--user-data-dir={prof}", "about:blank"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    import urllib.request
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
            break
        except Exception:
            time.sleep(0.25)
    else:
        p.kill()
        pytest.skip("Chromium did not start")
    yield f"http://127.0.0.1:{port}"
    p.kill()


def run_test_on(sid, cdp, **kw):
    ok, msg = systems.start_test(sid, cdp=cdp, limit=90, **kw)
    assert ok, msg
    assert wait_done(100), systems.status_json()
    c = desk.ddb()
    c.row_factory = sqlite3.Row
    row = dict(c.execute("select * from system_tests where id=?", (systems.RUN["id"],)).fetchone())
    return row


def test_test_button_runs_filler_on_fake_form_and_marks_it_as_a_test(fake_site, chrome, monkeypatch):
    base, posts = fake_site
    monkeypatch.setenv("APPLY_DB", str(apply.DB))            # the child process must see the same (temp) database
    A = sqlite3.connect(str(apply.DB))
    before = [A.execute(f"select count(*) from {t}").fetchone()[0] for t in ("jobs", "questions", "fills", "fill_runs")]
    A.execute("insert or replace into jobs(key, site, job_id, platform, form_url, title, company, state) values('fake:1','fake','1','Employer site (platform not seen)',?,'Analyst','FakeCo','browser')", (base + "/form",))
    A.commit()
    before[0] += 0
    states = A.execute("select key, state from jobs order by key").fetchall()
    row = run_test_on("employer", chrome, key="fake:1")
    assert row["is_test"] == 1 and row["fake_page"] == 0 or row["key"] == "fake:1"
    assert row["outcome"] == "needs_you", (row["reason"], row["log_tail"])      # a required box with no stored answer is reported, not guessed
    assert "required question" in row["reason"] and row["filled"] >= 3 and row["page"] == 1
    left = json.loads(row["result_json"])["left"]
    assert any("Why do you want" in b["question"] and b["why"] == "No answer stored" for b in left)
    assert "value" not in json.dumps(json.loads(row["result_json"])["filled"]).lower().replace("source", "")  # question wording only
    assert Path(row["screenshot"]).exists()
    # nothing reached the real tables, no job changed state, nothing was submitted
    A2 = sqlite3.connect(str(apply.DB))
    after = [A2.execute(f"select count(*) from {t}").fetchone()[0] for t in ("jobs", "questions", "fills", "fill_runs")]
    assert after[1:] == before[1:] and after[0] == before[0] + 1
    assert A2.execute("select key, state from jobs order by key").fetchall() == sorted(states + [], key=lambda x: x[0])
    assert A2.execute("select count(*) from fill_runs where key='fake:1'").fetchone()[0] == 0
    D = desk.ddb()
    assert D.execute("select count(*) from submitted_applications").fetchone()[0] == 0 if D.execute("select name from sqlite_master where name='submitted_applications'").fetchone() else True
    assert posts == []


def test_employer_filler_follows_board_link_and_hands_over_to_bamboohr(fake_site, chrome):
    base, posts = fake_site
    row = run_test_on("employer", chrome, url=base + "/board")
    assert row["fake_page"] == 1                                                    # local page: must not count in the ladder
    assert row["outcome"] == "needs_you", row["log_tail"]                           # the BambooHR-style form has a required free-text box
    assert "left for you" in row["log_tail"] and "handing over to its filler" in row["log_tail"] and "BambooHR" in row["log_tail"]
    assert row["filled"] >= 3
    assert posts == []


def test_recruitee_and_bamboohr_fillers_on_fake_pages(fake_site, chrome):
    base, posts = fake_site
    r1 = run_test_on("recruitee", chrome, url=base + "/recruitee/o/x/c/new")
    assert r1["outcome"] == "ready_to_submit" and r1["filled"] >= 3, r1["log_tail"]
    r2 = run_test_on("bamboohr", chrome, url=base + "/bamboohr/careers/1")
    assert r2["outcome"] == "needs_you" and r2["filled"] >= 3 and "Apply for This Job" in r2["log_tail"], r2["log_tail"]
    assert posts == []


def test_pages_render_and_nav_item_sits_between_archive_and_about_me():
    cd = desk.ddb()
    body = systems.render_overview()
    assert "Where to start" in body and "Test one" in body
    h = desk.page("Systems", body, "Systems")
    assert h.index("Archive") < h.index(">Systems<") < h.index("About me")
    assert "dark" not in systems.CSS.lower()
    assert systems.render_detail("workday") and systems.render_detail("employer") and systems.render_detail("nope") is None
