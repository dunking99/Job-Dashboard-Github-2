"""Part 5b review fixes (11 Dec). Made-up jobs only."""
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import apply  # noqa: E402
import desk  # noqa: E402


def _rows(n, prefix="dummy"):
    return [{"key": f"{prefix}:{i}", "site": prefix, "job_id": str(i), "title": f"Analyst {i}", "company": "Acme",
             "location": "London", "score": 80, "band": "Strong", "platform": "Greenhouse"} for i in range(n)]


def test_queue_list_shows_a_next_link_and_later_pages(tmp_path):
    lists = {"to_apply": _rows(120), "needs_you": [], "applications": [], "archive": []}
    with patch.object(desk, "DESK_DB", str(tmp_path / "d.sqlite")), patch.object(desk, "get_desk_four_lists", return_value=lists):
        p1 = desk.queue_page({"tab": ["to_apply"]})
        p3 = desk.queue_page({"tab": ["to_apply"], "page": ["3"]})
    assert "Page 1 of 3" in p1 and ">Next<" in p1 and ">Previous<" not in p1
    assert "Analyst 49" in p1 and "Analyst 50" not in p1
    assert "Analyst 100" in p3 and "Analyst 0<" not in p3 and ">Previous<" in p3 and ">Next<" not in p3


def test_origin_check_only_allows_this_computer():
    ok = desk.is_origin_allowed
    for good in ("http://127.0.0.1:7513", "http://localhost:7513/job?key=x"):
        assert ok(good) is True, good
    for bad in ("null", "http://evil.test", "http://127.0.0.1.evil.test", "https://8513-abc.e2b.app",
                "https://x.arena.ai", "", None):
        assert ok(bad) is False, bad


def test_failed_submission_record_does_not_leave_the_database_locked(tmp_path):
    db = str(tmp_path / "d.sqlite")
    with patch.object(desk, "DESK_DB", db), patch.object(apply, "get_fill_boxes", side_effect=RuntimeError("boom")):
        desk.ddb().close()
        caught = None
        try:
            desk.record_submission("dummy:1")
        except RuntimeError as ex:
            caught = ex                       # keeps the traceback (and any open connection) alive
        assert caught is not None
        other = sqlite3.connect(db, timeout=0.3)
        try:
            other.execute("begin immediate")  # fails with 'database is locked' if the failed call kept its write lock
            other.rollback()
        finally:
            other.close()
        c = desk.ddb()
        assert c.execute("select count(*) from track where key='dummy:1'").fetchone()[0] == 0, "half-done submission was kept"
        c.close()


# ---- wrong reason when a box throws its value away (needs the browser fixture from stage 1) ----
from test_part5b_stage1 import browser, setup_dbs, FAKE_ME  # noqa: E402,F401


def test_box_that_throws_value_away_is_not_reported_as_no_form(browser, tmp_path):
    app_db, dsk_db = setup_dbs(tmp_path, "gh:s1_advert")
    html = """<html><body><h1>Apply</h1><form>
      <label for="first_name">First name</label>
      <input id="first_name" name="first_name" type="text" oninput="this.value=''">
      <button type="submit">Submit application</button></form></body></html>"""
    page = browser.new_page()
    page.set_content(html)
    with patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(dsk_db)):
        res = apply.fill_job(key="gh:s1_advert", page=page, me=FAKE_ME, watch=False, platform="Lever")
    page.close()
    assert res["status"] == "needs_you", res
    assert "No application form" not in res["reason"], res["reason"]
    assert "filled none" in res["reason"], res["reason"]


# ---- the four lists ----
from test_part5b_stage3 import setup_stage3_dbs  # noqa: E402
from pathlib import Path as _P  # noqa: E402


def _run(c, key, at, status):
    c.execute("INSERT INTO fill_runs(key, run_at, status, reason, page, cv_file, cv_pages, letter_action, filled_count, left_count) "
              "VALUES(?,?,?,?,1,'',1,'',1,0)", (key, at, status, ""))


def test_four_lists_use_latest_run_and_include_jobs_not_in_queue(tmp_path):
    app_db, dsk_db = setup_stage3_dbs(tmp_path)
    d = sqlite3.connect(dsk_db)
    d.execute("INSERT INTO queue VALUES('s:fixed', 's', '1', 'Eng', 'Acme', 'London', 9, 'top', '', '', 'j', 'a', '2026-12-31', '', 'Greenhouse', 'f')")
    d.execute("INSERT INTO track VALUES('s:finderapplied', 'applied', '2026-12-10 12:00:00', '2026-12-10 12:00:00', '')")
    d.commit(); d.close()
    a = sqlite3.connect(app_db)
    _run(a, "s:fixed", "2026-12-09 10:00:00", "needs_you")        # old failure ...
    _run(a, "s:fixed", "2026-12-10 10:00:00", "ready_to_submit")  # ... fixed by a later run
    _run(a, "s:finderstuck", "2026-12-10 10:00:00", "stuck")      # finder job, never in the Queue
    a.commit(); a.close()
    fake = lambda k: {"key": k, "title": "T " + k, "company": "Co", "platform": "Greenhouse"}
    with patch.object(desk, "DESK_DB", _P(dsk_db)), patch.object(apply, "db", side_effect=lambda: sqlite3.connect(app_db)), \
         patch.object(desk, "row_by_key", side_effect=fake):
        desk.init_auto_fill_queue()
        L = desk.get_desk_four_lists()
    keys = {n: [r["key"] for r in rows] for n, rows in L.items()}
    assert "s:fixed" in keys["to_apply"] and "s:fixed" not in keys["needs_you"], keys
    assert "s:finderapplied" in keys["applications"], keys
    assert "s:finderstuck" in keys["needs_you"], keys


# ---- Auto-Fill / Watch buttons ----
from test_part4_fixes_11dec import _Req  # noqa: E402


def test_fill_button_queues_the_job_and_honours_watch(tmp_path):
    db = str(tmp_path / "d.sqlite")
    ran = []
    with patch.object(desk, "DESK_DB", db), patch.object(desk, "can_autofill", return_value=True), \
         patch.object(desk, "run_fill", side_effect=lambda k: ran.append(k)), \
         patch.object(desk, "row_by_key", return_value={"key": "dummy:1", "title": "T", "company": "C"}):
        desk.init_auto_fill_queue()
        out = _Req().post("/fill", {"key": "dummy:1", "has_watch": "1"})           # Watch box left unticked
        out2 = _Req().post("/fill", {"key": "dummy:2", "has_watch": "1", "watch": "1"})  # ticked
        out3 = _Req().post("/fill", {"key": "dummy:3"})                                 # form with no Watch box
        c = desk.ddb()
        rows = {k: w for k, w in c.execute("select key, watch from auto_fill_queue")}
        c.close()
    assert ran == [], "the fill ran inside the web request"
    assert rows == {"dummy:1": 0, "dummy:2": 1, "dummy:3": 1}, rows
    assert "Queued" in out[0] and "/fill?key" not in out[0], out
