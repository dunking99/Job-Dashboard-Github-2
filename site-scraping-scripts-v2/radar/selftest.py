"""Built-in tests.   python server.py --selftest      (or add --root DEST for a fake project)

Uses temporary data and no internet.  Every expected value below was typed by hand from the
fake rows in make_fake_data.py, not produced by the code under test.
Data-specific checks run only for the fake project (it contains FAKE_PROJECT.txt).
"""
import datetime as dt
import hashlib
import http.client
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import make_fake_data  # noqa: E402
import radarcore as rc  # noqa: E402


class T:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def ok(self, name, cond, info=""):
        if cond:
            self.passed += 1
            print("  PASS  " + name)
        else:
            self.failed += 1
            print("  FAIL  %s%s" % (name, ("   -> " + str(info)) if info else ""))

    def eq(self, name, got, want):
        self.ok(name, got == want, "got %r, wanted %r" % (got, want))

    def section(self, title):
        print("\n" + title)


def tree_hash(folder):
    out = {}
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file():
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            out[str(p.relative_to(folder))] = h.hexdigest()
    return out


def D(s):
    return dt.date.fromisoformat(s)


def entry(name, opens="", closes="", conf="confirmed", scheme="Graduate Scheme", cycle=None, aliases=None, notes=""):
    return {"name": name, "scheme": scheme, "opens": opens, "closes": closes, "confidence": conf,
            "cycle_year": cycle, "aliases": aliases or [], "notes": notes, "sector": "Finance"}


def add_all(app, entries):
    own = app.db()
    try:
        return [rc.save_entry(own, e) for e in entries]
    finally:
        own.close()


def unfold(ics):
    return ics.replace("\r\n ", "")


# ---------------------------------------------------------------------------------------------
def part_names(t):
    t.section("1. Employer name matching")
    t.eq("normalise 'Deloitte LLP'", rc.norm_name("Deloitte LLP"), "deloitte")
    t.eq("normalise 'Deloitte UK LLP'", rc.norm_name("Deloitte UK LLP"), "deloitte")
    t.eq("normalise 'Ernst & Young LLP'", rc.norm_name("Ernst & Young LLP"), "ernst and young")
    t.eq("normalise 'J.P. Morgan'", rc.norm_name("J.P. Morgan"), "jp morgan")
    t.eq("normalise 'The Bank of England'", rc.norm_name("The Bank of England"), "bank of england")
    t.eq("normalise 'Rothschild & Co'", rc.norm_name("Rothschild & Co"), "rothschild")
    m = rc.Matcher([{"id": 1, "name": "Deloitte", "aliases": []},
                    {"id": 2, "name": "Bank of England", "aliases": []},
                    {"id": 3, "name": "EY", "aliases": ["Ernst & Young"]},
                    {"id": 4, "name": "Aviva", "aliases": []}])
    for company, want in [("Deloitte", "deloitte"), ("Deloitte LLP", "deloitte"), ("DELOITTE UK", "deloitte"),
                          ("Ernst & Young LLP", "ey"), ("EY", "ey"), ("The Bank of England", "bank of england"),
                          ("Aviva plc", "aviva")]:
        t.eq("'%s' matches %s" % (company, want), m.group_for(company), want)
    for company in ["Bank of America", "Deloitte Digital", "Honey Ltd", "Grey Ltd", "Aviva Investors", "Avivaa",
                    "England Bank", "_unknown_", "", None]:
        t.eq("look-alike %r does NOT match" % (company,), m.group_for(company), None)
    m2 = rc.Matcher([{"id": 1, "name": "Alpha", "aliases": ["Shared Name"]}, {"id": 2, "name": "Beta", "aliases": ["Shared Name"]}])
    t.eq("an alias used by two employers is reported as a conflict", len(m2.conflicts), 1)
    t.eq("title: Graduate Analyst", rc.looks_like_grad("Graduate Analyst"), ["graduate"])
    t.eq("title: Graduate Programme 2027", rc.looks_like_grad("Graduate Programme 2027"), ["graduate", "programme"])
    t.eq("title: Trainee Economist", rc.looks_like_grad("Trainee Economist"), ["trainee"])
    t.eq("title: Junior Research Assistant", rc.looks_like_grad("Junior Research Assistant"), ["junior"])
    t.eq("title: Programme Manager is not a scheme", rc.looks_like_grad("Programme Manager, Finance Transformation"), [])
    t.eq("title: Pension Scheme Administrator is not a scheme", rc.looks_like_grad("Pension Scheme Administrator"), [])
    t.eq("title: Internal Audit Manager is not an internship", rc.looks_like_grad("Internal Audit Manager"), [])
    t.eq("desk key splits at the FIRST colon", rc.split_key("indeed:greenhouse:aviva:4940752101"),
         ("indeed", "greenhouse:aviva:4940752101"))
    t.eq("safe link: https kept", rc.safe_http("https://example.com/a?b=1"), "https://example.com/a?b=1")
    t.eq("safe link: javascript removed", rc.safe_http("javascript:alert(1)"), "")
    t.eq("safe link: data removed", rc.safe_http("data:text/html,x"), "")


def part_dates(t):
    t.section("2. Dates: unknown, passed, estimates")
    t.eq("'_unknown_' is no date", rc.parse_date("_unknown_"), None)
    t.eq("empty is no date", rc.parse_date(""), None)
    t.eq("None is no date", rc.parse_date(None), None)
    t.eq("30 February is no date", rc.parse_date("2026-02-30"), None)
    t.eq("UK format is not guessed", rc.parse_date("20/12/2026"), None)
    t.eq("ISO date-time keeps the date", rc.parse_date("2026-12-20T10:00:00"), D("2026-12-20"))

    def st(o, c, conf, ov="", desk=False):
        return rc.stage_for({"opens": o, "closes": c, "confidence": conf, "stage_override": ov}, D("2026-12-01"), 7, desk)[0]
    t.eq("opens in future -> not open", st("2026-12-10", "2026-12-20", "confirmed"), "not open")
    t.eq("closes in 4 days -> closing soon", st("2026-11-01", "2026-12-05", "confirmed"), "closing soon")
    t.eq("closes today -> closing soon", st("2026-11-01", "2026-12-01", "advert"), "closing soon")
    t.eq("closes in two months -> open", st("2026-11-01", "2027-01-31", "confirmed"), "open")
    t.eq("closing date passed -> closed", st("2026-10-01", "2026-11-30", "confirmed"), "closed")
    t.eq("ESTIMATE dates are never shown as open", st("2026-11-01", "2027-01-31", "estimate"), "not open")
    t.eq("ESTIMATE dates are never shown as closed", st("2026-10-01", "2026-11-30", "estimate"), "not open")
    t.eq("no dates -> not open", st("", "", "confirmed"), "not open")
    t.eq("manual 'applied' wins", st("2026-10-01", "2026-11-30", "confirmed", "applied"), "applied")
    t.eq("desk says applied -> applied", st("", "", "estimate", desk=True), "applied")
    t.eq("desk applied does not reopen a closed scheme", st("2026-10-01", "2026-11-30", "confirmed", desk=True), "closed")


def fresh_app(base, scripts, name):
    return rc.App(scripts, Path(base) / (name + ".sqlite"))


WATCH = [
    entry("Deloitte", conf="estimate", scheme="Graduate Programme"),
    entry("Bank of England", conf="estimate", scheme="Graduate Programme"),
    entry("EY", conf="estimate", scheme="Graduate Programme", aliases=["Ernst & Young"]),
    entry("Aviva", conf="estimate", scheme="Graduate Programme"),
    entry("KPMG", conf="estimate", scheme="Graduate Programme"),
    entry("Institute for Fiscal Studies", conf="estimate", scheme="Entry-level roles"),
    entry("Civil Service", conf="estimate", scheme="Fast Stream"),
    entry("Resolution Foundation", conf="estimate", scheme="Entry-level roles"),
]
EXPECTED_FIRST = {("indeed", "in-001"), ("indeed", "in-004"), ("indeed", "in-006"), ("indeed", "in-007"),
                  ("indeed", "greenhouse:aviva:4940752101"), ("indeed", "in-009"), ("indeed", "in-011"),
                  ("linkedin", "li-001"), ("linkedin", "li-002"), ("linkedin", "in-001"),
                  ("adzuna", "az-001"), ("policy_orgs", "po-001")}
NOT_MATCHED = [("indeed", "in-002"), ("indeed", "in-003"), ("indeed", "in-005"), ("indeed", "in-010"),
               ("indeed", "in-012"), ("indeed", "in-013"), ("linkedin", "li-003"), ("adzuna", "az-002"),
               ("policy_orgs", "po-002"), ("efinancialcareers", "ef-001")]


def part_project(t, base, scripts):
    t.section("3. Finding adverts in the fake databases")
    app = fresh_app(base, scripts, "proj")
    keys = [s["key"] for s in app.sources]
    t.eq("11 sources (6 from sources.py + 5 radar defaults)", len(keys), 11)
    t.eq("'indeed' listed once", keys.count("indeed"), 1)
    t.ok("defaults added: jooble_site, findajob, intl_orgs, eurobrussels, public_extra",
         all(k in keys for k in ["jooble_site", "findajob", "intl_orgs", "eurobrussels", "public_extra"]))
    found = sorted(s["key"] for s in app.sources if os.path.isfile(s["path"]))
    t.eq("databases found", found, ["adzuna", "efinancialcareers", "indeed", "linkedin", "policy_orgs"])
    add_all(app, WATCH)
    r1 = rc.run_check(app)
    got = {(n["site"], n["job_id"]) for n in r1["new"]}
    t.eq("first check: 12 new proposed matches", r1["new_count"], 12)
    t.eq("first check: exactly the expected adverts", got, EXPECTED_FIRST)
    t.ok("unrelated / look-alike adverts were NOT proposed", not any(x in got for x in NOT_MATCHED),
         [x for x in NOT_MATCHED if x in got])
    status = {s["key"]: s["status"] for s in r1["sources"]}
    t.eq("missing database reported as not found", status["gradcracker"], "not found")
    t.eq("present database reads ok", status["indeed"], "ok")
    r2 = rc.run_check(app)
    t.eq("second check reports nothing old", r2["new_count"], 0)
    t.eq("second check read no rows again", sum(s["scanned"] for s in r2["sources"]), 0)

    own = app.db()
    closed = {(r["site"], r["job_id"]) for r in own.execute("SELECT site, job_id FROM matches WHERE closed=1")}
    t.eq("closed: passed closing date, or missing from job_order", closed, {("indeed", "in-006"), ("indeed", "in-011")})
    own.close()

    lm = rc.list_matches(app, "pending")
    by = {(m["site"], m["job_id"]): m for m in lm["matches"]}
    t.eq("pending count", lm["counts"]["pending"], 12)
    t.eq("scored_at read from scores.sqlite", lm["scored_at"], "2026-11-29 04:10")
    a = by[("indeed", "in-001")]
    t.eq("score read by site KEY", a["score"]["score"], 82)
    t.eq("reasons explained in plain English", a["score"]["reasons"][0], "+35 'graduat*' in title (Graduate)")
    t.ok("shortlist found by LABEL (Indeed)", a["shortlisted"])
    t.eq("application status from desk", a["desk_status"], "applied")
    t.eq("first_seen kept when the column exists", a["first_seen"], "2026-11-23")
    t.eq("same job_id on another site is a separate advert", by[("linkedin", "in-001")]["site_label"], "LinkedIn")
    t.eq("no first_seen column -> blank", by[("linkedin", "li-002")]["first_seen"], "")
    t.eq("unknown posted date stays blank", by[("linkedin", "li-001")]["posted"], "")
    t.eq("unscored advert shows as not scored (None, not 0)", by[("linkedin", "li-001")]["score"], None)
    t.ok("duplicate flag read", by[("indeed", "in-007")]["score"]["dup"])
    t.eq("javascript: link is not served as a link", by[("indeed", "in-007")]["url"], "")
    t.eq("https apply link kept", by[("indeed", "in-007")]["apply_url"], "https://example.com/apply/in-007")
    t.ok("markup kept as plain text for the page to escape", "<script>" in by[("indeed", "in-007")]["title"])
    c = by[("indeed", "greenhouse:aviva:4940752101")]
    t.eq("colon job id: desk status found", c["desk_status"], "to do")
    t.ok("colon job id advert is not closed", not c["closed"])
    t.ok("shortlist label trap (Adzuna)", by[("adzuna", "az-001")]["shortlisted"])
    t.ok("score level Graduate proposes a plain title", "level: Graduate" in by[("indeed", "in-009")]["why"])
    t.ok("closing date passed explained", by[("indeed", "in-006")]["closed"] and "passed" in by[("indeed", "in-006")]["closed_why"])
    t.ok("not on site's list explained", by[("indeed", "in-011")]["closed"] and "latest list" in by[("indeed", "in-011")]["closed_why"])

    # decisions are remembered
    own = app.db()
    ids = {(r["site"], r["job_id"]): r["id"] for r in own.execute("SELECT id, site, job_id FROM matches")}
    rc.decide_matches(own, [ids[("indeed", "in-001")]], "confirmed", apply_dates=True)
    rc.decide_matches(own, [ids[("linkedin", "li-002")]], "confirmed")
    rc.decide_matches(own, [ids[("indeed", "in-004")]], "rejected")
    dl = [e for e in rc.load_entries(own) if e["name"] == "Deloitte"][0]
    t.eq("advert dates copied: opens", dl["opens"], "2026-11-10")
    t.eq("advert dates copied: closes", dl["closes"], "2026-12-20")
    t.eq("copied dates are marked 'from an advert'", dl["confidence"], "advert")
    own.close()
    r3 = rc.run_check(app, full=True)
    t.eq("deep check re-reads all 22 rows", sum(s["scanned"] for s in r3["sources"]), 22)
    t.eq("deep check reports nothing old as new", r3["new_count"], 0)
    own = app.db()
    st = {(r["site"], r["job_id"]): r["status"] for r in own.execute("SELECT site, job_id, status FROM matches")}
    own.close()
    t.eq("confirmed stays confirmed", st[("linkedin", "li-002")], "confirmed")
    t.eq("rejected stays rejected", st[("indeed", "in-004")], "rejected")
    t.eq("others still pending", sum(1 for v in st.values() if v == "pending"), 9)
    pe = rc.entries_payload(app)
    t.eq("Deloitte shows 'applied' because the desk says so", [e for e in pe["entries"] if e["name"] == "Deloitte"][0]["stage"], "applied")
    add_all(app, [entry("Bank of America", conf="estimate")])
    r4 = rc.run_check(app)
    t.eq("adding an employer finds only its adverts", {(n["site"], n["job_id"]) for n in r4["new"]}, {("indeed", "in-003")})

    # add from a job
    job = rc.lookup_job(app, "indeed", "greenhouse:aviva:4940752101")
    t.eq("job lookup with a colon id", job["title"], "Graduate Programme")
    for bad in [("nosuch", "x"), ("indeed", "does-not-exist")]:
        try:
            rc.lookup_job(app, *bad)
            t.ok("lookup %r fails safely" % (bad,), False)
        except ValueError:
            t.ok("lookup %r fails safely" % (bad,), True)
    eid = rc.add_from_job(app, {"site": "indeed", "job_id": "greenhouse:aviva:4940752101", "name": "Aviva", "scheme": "Graduate Programme 2027"})
    own = app.db()
    ne = own.execute("SELECT * FROM entries WHERE id=?", (eid,)).fetchone()
    t.eq("from a job: opens from posted date", ne["opens"], "2026-11-25")
    t.eq("from a job: closes from closing date", ne["closes"], "2027-01-15")
    t.eq("from a job: marked 'advert'", ne["confidence"], "advert")
    t.eq("from a job: the advert is now confirmed", own.execute("SELECT status FROM matches WHERE job_id='greenhouse:aviva:4940752101'").fetchone()[0], "confirmed")
    own.close()

    t.section("4. A new advert is picked up without re-reading everything")
    p2 = make_fake_data.build(Path(base) / "fake2")
    sc2 = p2 / "site-scraping-scripts"
    app2 = fresh_app(base, sc2, "proj2")
    add_all(app2, [entry("Deloitte", conf="estimate")])
    q1 = rc.run_check(app2)
    t.eq("Deloitte only: 4 adverts at first", q1["new_count"], 4)
    con = sqlite3.connect(str(sc2 / "indeed" / "indeed.sqlite"))
    con.execute("INSERT INTO jobs VALUES('in-099','indeed','Graduate Scheme 2027','Deloitte LLP','London','Competitive','',"
                "'2026-11-30','2027-01-05','https://example.com/in-099','','{}','2026-11-30','2026-11-30')")
    con.execute("INSERT INTO job_order VALUES('in-099', 99)")
    con.commit()
    con.close()
    q2 = rc.run_check(app2)
    t.eq("exactly one new advert", [(n["site"], n["job_id"]) for n in q2["new"]], [("indeed", "in-099")])
    t.eq("only the one new row was read", {s["key"]: s["scanned"] for s in q2["sources"]}["indeed"], 1)
    t.eq("other databases were not re-read", {s["key"]: s["scanned"] for s in q2["sources"]}["linkedin"], 0)
    q3 = rc.run_check(app2)
    t.eq("and then nothing is new again", q3["new_count"], 0)

    t.section("5. A locked database is skipped safely")
    import shutil
    lockdir = Path(base) / "lock"
    lockdir.mkdir(exist_ok=True)
    copy = lockdir / "locked.sqlite"
    shutil.copyfile(str(sc2 / "linkedin" / "linkedin.sqlite"), str(copy))
    lc = sqlite3.connect(str(copy), isolation_level=None)
    lc.execute("BEGIN EXCLUSIVE")
    own2 = app2.db()
    matcher = rc.Matcher(rc.load_entries(own2))
    old = rc.DB_TIMEOUT
    rc.DB_TIMEOUT = 0.2
    try:
        res = rc.scan_source(own2, {"key": "locktest", "label": "Locked", "path": str(copy)}, matcher, None, False, 0)
    finally:
        rc.DB_TIMEOUT = old
    t.eq("locked database reported as locked", res["status"], "locked")
    t.eq("nothing added from a locked database", res["new"], [])
    lc.execute("ROLLBACK")
    lc.close()
    res = rc.scan_source(own2, {"key": "locktest", "label": "Locked", "path": str(copy)}, matcher, None, False, 0)
    t.eq("after the lock is released it reads fine", res["status"], "ok")
    own2.close()


def part_predictions(t, base, scripts):
    t.section("6. Estimates show their evidence")
    app = fresh_app(base, scripts, "pred")
    add_all(app, [
        entry("Test Co", "2023-09-03", "2023-10-31", cycle=2023, scheme="Grad Scheme"),
        entry("Test Co", "2024-09-01", "2024-10-31", cycle=2024, scheme="Grad Scheme"),
        entry("Test Co", "2025-09-01", "2025-10-31", cycle=2025, scheme="Grad Scheme"),
        entry("Test Co", "2022-01-01", "", conf="estimate", cycle=2022, scheme="Grad Scheme"),
        entry("Solo Co", "2025-10-01", "2025-11-15", cycle=2025, scheme="Scheme"),
        entry("Guess Co", "2025-06-01", "2025-07-01", conf="estimate", scheme="Scheme"),
    ])
    preds = {p["name"]: p for p in rc.entries_payload(app)["predictions"]}
    p = preds["Test Co"]
    t.eq("three cycles: expected opening", p["expected_open"], "2027-09-01")
    t.eq("three cycles: expected closing", p["expected_close"], "2027-10-31")
    t.eq("three cycles counted (the estimate row is not evidence)", p["cycles"], 3)
    t.eq("evidence years listed", [e["year"] for e in p["evidence"]], [2023, 2024, 2025])
    t.eq("evidence dates listed", [e["opens"] for e in p["evidence"]], ["2023-09-03", "2024-09-01", "2025-09-01"])
    t.ok("labelled as an estimate", p["estimate"] is True)
    s = preds["Solo Co"]
    t.eq("one cycle: expected opening", s["expected_open"], "2027-10-01")
    t.ok("one cycle is called out as not a pattern", "one cycle" in s["strength"])
    t.ok("estimate-only history gives no prediction", "Guess Co" not in preds)


def part_alerts(t, base, scripts):
    t.section("7. Alerts, summary, clashes, missed schemes, CSV")
    app = fresh_app(base, scripts, "alerts")
    ids = add_all(app, [
        entry("Closing Co", "2026-11-01", "2026-12-05"),
        entry("Clash Co", "2026-11-01", "2026-12-07"),
        entry("Opening Co", "2026-12-10", "2027-01-10"),
        entry("Guess Co", "2026-12-15", "", conf="estimate"),
        entry("Gone Co", "2026-10-01", "2026-11-15"),
        entry("Blank Co", "", "", conf="estimate"),
    ])
    nm = dict(zip(["Closing Co", "Clash Co", "Opening Co", "Guess Co", "Gone Co", "Blank Co"], ids))
    inv = {v: k for k, v in nm.items()}
    pe = rc.entries_payload(app)
    stages = {e["name"]: e["stage"] for e in pe["entries"]}
    t.eq("stages", stages, {"Closing Co": "closing soon", "Clash Co": "closing soon", "Opening Co": "not open",
                            "Guess Co": "not open", "Gone Co": "closed", "Blank Co": "not open"})
    al = rc.alerts_payload(app)["alerts"]

    def names(kind):
        return {inv.get(a["entry_id"]) for a in al if a["kind"] == kind}
    t.eq("closes-soon alerts", names("closes_soon"), {"Closing Co", "Clash Co"})
    t.eq("opens-soon alerts", names("opens_soon"), {"Opening Co"})
    t.eq("expected-to-open alerts", names("expected_open"), {"Guess Co"})
    t.ok("expected-open alert is marked estimate", all(a["estimate"] for a in al if a["kind"] == "expected_open"))
    t.ok("opens-soon / closes-soon are never estimates", not any(a["estimate"] for a in al if a["kind"] in ("opens_soon", "closes_soon")))
    t.ok("no alert for closed or blank schemes", not ({nm["Gone Co"], nm["Blank Co"]} & {a["entry_id"] for a in al}))
    t.eq("closing in 4 days is a warning, not urgent", [a["level"] for a in al if a["entry_id"] == nm["Closing Co"]], ["warn"])
    cards = rc.summary_payload(app)["cards"]
    t.eq("summary card titles", [c["title"] for c in cards], ["New matches", "Closing soon", "Opening soon"])
    t.eq("summary card values", [c["value"] for c in cards], ["0", "2", "1"])
    t.ok("summary cards have detail and path text", all(isinstance(c["detail"], str) and c["path"].startswith("/") for c in cards))
    ins = rc.insights_payload(app)
    t.eq("one clash of deadlines", len(ins["clashes"]), 1)
    t.eq("clash holds the two close dates", {i["name"] for i in ins["clashes"][0]["items"]}, {"Closing Co", "Clash Co"})
    gone = [m for m in ins["missed"] if m["name"] == "Gone Co"]
    t.eq("missed scheme listed", len(gone), 1)
    t.eq("missed scheme: expected return", gone[0]["returns"]["expected_open"], "2027-10-01")
    t.ok("missed scheme: return is an estimate from one cycle", gone[0]["returns"]["estimate"] and "one cycle" in gone[0]["returns"]["strength"])

    # CSV
    add_all(app, [entry("=SUM(1,1) Ltd", "2027-02-01", "2027-03-01", aliases=["SUM Ltd"])])
    own = app.db()
    text = rc.export_csv(own)
    own.close()
    t.ok("CSV: formula-looking text is neutralised", "'=SUM(1,1) Ltd" in text)
    app2 = fresh_app(base, scripts, "csv2")
    own2 = app2.db()
    r = rc.import_csv(own2, text)
    t.eq("CSV import: 7 added", (r["added"], r["updated"], r["skipped"]), (7, 0, 0))
    names2 = {e["name"] for e in rc.load_entries(own2)}
    t.ok("CSV round trip restores the original text", "=SUM(1,1) Ltd" in names2 and "Opening Co" in names2)
    t.eq("CSV round trip keeps dates", [e["opens"] for e in rc.load_entries(own2) if e["name"] == "Opening Co"], ["2026-12-10"])
    t.eq("CSV round trip keeps aliases", [e["aliases"] for e in rc.load_entries(own2) if e["name"] == "=SUM(1,1) Ltd"], [["SUM Ltd"]])
    r = rc.import_csv(own2, text)
    t.eq("CSV import again: nothing duplicated", (r["added"], r["updated"]), (0, 7))
    r = rc.import_csv(own2, "name,scheme,opens,closes\nDelta Bank,Grad Scheme,31/12/2026,\nEcho Ltd,X,2026-12-10,2026-12-01\n")
    t.eq("CSV: one added, one refused", (r["added"], r["skipped"]), (1, 1))
    t.eq("CSV: a date in the wrong format is left blank, never guessed", [e["opens"] for e in rc.load_entries(own2) if e["name"] == "Delta Bank"], [""])
    own2.close()


def part_ics(t, base, scripts):
    t.section("8. Calendar file (.ics)")
    app = fresh_app(base, scripts, "ics")
    add_all(app, [
        entry("Alpha Bank", "2026-12-10", "2026-12-20", notes="Check eligibility, then apply; bring ID"),
        entry("Beta Capital", "2027-09-01", "", conf="estimate"),
        entry("Gamma, Ltd", "", "", conf="estimate"),
    ])
    own = app.db()
    one = rc.build_ics(own)
    two = rc.build_ics(own)
    own.close()
    flat = unfold(one)
    t.ok("starts and ends as a calendar", one.startswith("BEGIN:VCALENDAR\r\n") and one.endswith("END:VCALENDAR\r\n"))
    t.eq("every line ends CRLF", one.count("\n"), one.count("\r\n"))
    t.ok("no line longer than 75 bytes", all(len(l.encode("utf-8")) <= 75 for l in one.split("\r\n")))
    t.eq("3 events (opens+closes, estimate opens, nothing for undated)", one.count("BEGIN:VEVENT"), 3)
    uids = re.findall(r"^UID:(.*)$", flat, re.M)
    uids2 = re.findall(r"^UID:(.*)$", unfold(two), re.M)
    t.eq("3 different UIDs", len(set(uids)), 3)
    t.eq("UIDs identical on a second export (no duplicates on re-import)", uids, uids2)
    t.eq("only the estimate is marked ESTIMATE", len(re.findall(r"^SUMMARY:ESTIMATE: ", flat, re.M)), 1)
    t.eq("only the estimate is TENTATIVE", flat.count("STATUS:TENTATIVE"), 1)
    t.ok("commas and semicolons escaped", "Check eligibility\\, then apply\\; bring ID" in flat)
    t.ok("all-day start and exclusive end", "DTSTART;VALUE=DATE:20261210" in flat and "DTEND;VALUE=DATE:20261211" in flat)
    t.eq("4 reminders (1 on opens, 2 on closes, 1 on estimate)", flat.count("BEGIN:VALARM"), 4)


def part_server(t, base, scripts, is_fake):
    t.section("9. Web server safety")
    import server
    app = fresh_app(base, scripts, "srv")
    srv = server.make_server(app, 0)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()

    def req(method, path, body=None, headers=None, json_body=True):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        h = {}
        data = None
        if method == "POST":
            h = {"Content-Type": "application/json", "Origin": "http://127.0.0.1:%d" % port}
            data = json.dumps(body or {}).encode("utf-8")
        h.update(headers or {})
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        raw = r.read()
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        try:
            js = json.loads(raw.decode("utf-8")) if "json" in hdrs.get("content-type", "") else None
        except ValueError:
            js = None
        return r.status, js, raw, hdrs
    try:
        s, js, raw, h = req("GET", "/api/health")
        t.ok("health", s == 200 and js == {"ok": True, "key": "radar"}, js)
        t0 = time.perf_counter()
        s, js, raw, h = req("GET", "/api/summary")
        dt_s = time.perf_counter() - t0
        t.ok("summary has cards", s == 200 and len(js["cards"]) == 3 and all(set(c) == {"title", "value", "detail", "path"} for c in js["cards"]), js)
        t.ok("summary is fast (under 1 second)", dt_s < 1.0, "%.3fs" % dt_s)
        s, js, raw, h = req("GET", "/api/health", headers={"Host": "evil.example.com"})
        t.eq("wrong Host refused", s, 403)
        s, js, raw, h = req("POST", "/api/settings", {"close_days": 3}, headers={"Origin": "http://evil.example"})
        t.eq("POST from another website refused", s, 403)
        s, js, raw, h = req("POST", "/api/settings", {"close_days": 3}, headers={"Origin": "null"})
        t.eq("POST with Origin null refused", s, 403)
        s, js, raw, h = req("POST", "/api/settings", {"close_days": 3}, headers={"Content-Type": "text/plain"})
        t.eq("POST that is not JSON refused", s, 415)
        s, js, raw, h = req("GET", "/api/entries")
        t.eq("settings unchanged after refused POSTs", js["settings"]["close_days"], 7)
        s, js, raw, h = req("POST", "/api/settings", {"close_days": 5})
        t.eq("legitimate POST accepted", s, 200)
        s, js, raw, h = req("GET", "/api/entries")
        t.eq("settings saved", js["settings"]["close_days"], 5)
        s, js, raw, h = req("POST", "/api/entries/save", {"name": "Bad Date Co", "opens": "tomorrow"})
        t.ok("bad date refused with a plain message", s == 400 and "not a valid date" in js["error"], js)
        s, js, raw, h = req("GET", "/api/entries/save")
        t.eq("changing data by GET is not possible", s, 404)
        s, js, raw, h = req("GET", "/api/health", headers={"Origin": "http://127.0.0.1:8600"})
        t.eq("Mission Control may read health", h.get("access-control-allow-origin"), "http://127.0.0.1:8600")
        s, js, raw, h = req("GET", "/api/summary", headers={"Origin": "http://evil.example"})
        t.ok("other sites get no cross-origin permission", "access-control-allow-origin" not in h)
        s, js, raw, h = req("GET", "/api/entries")
        before = len(js["entries"])
        s, js, raw, h = req("GET", "/job?site=indeed&job_id=in-001")
        t.ok("/job page loads as HTML", s == 200 and "text/html" in h["content-type"])
        s, js, raw, h = req("GET", "/company?name=Deloitte")
        t.ok("/company page loads as HTML", s == 200 and "text/html" in h["content-type"])
        s, js, raw, h = req("GET", "/api/entries")
        t.eq("visiting /job and /company changed nothing", len(js["entries"]), before)
        t.ok("security headers present", "content-security-policy" in h and h.get("x-content-type-options") == "nosniff")
        s, js, raw, h = req("GET", "/../radarcore.py")
        t.eq("source files are not served", s, 404)
        with open(os.path.join(HERE, "static", "app.js"), "r", encoding="utf-8") as f:
            code = f.read()
        t.ok("page code never writes HTML strings (text is escaped by construction)",
             not re.search(r"\.innerHTML\s*[+]?=|insertAdjacentHTML|document\.write|\beval\(", code))
        if is_fake:
            s, js, raw, h = req("GET", "/api/job?site=indeed&job_id=greenhouse:aviva:4940752101")
            t.ok("/api/job with a colon id", s == 200 and js["title"] == "Graduate Programme", js)
            s, js, raw, h = req("POST", "/api/entries/save", {"name": "Deloitte", "scheme": "Grad", "confidence": "estimate"})
            t.eq("watch an employer through the API", s, 200)
            s, js, raw, h = req("POST", "/api/check", {})
            t.ok("check starts", s == 200 and js["started"] is True, js)
            for _ in range(100):
                time.sleep(0.2)
                s, js, raw, h = req("GET", "/api/check/status")
                if not js["running"]:
                    break
            t.ok("check finished with 4 Deloitte adverts", js["result"] is not None and js["result"]["new_count"] == 4, js)
            s, js, raw, h = req("GET", "/api/matches?status=pending")
            t.eq("matches listed", len(js["matches"]), 4)
            s, js, raw, h = req("GET", "/api/calendar.ics")
            t.ok("ics download", s == 200 and raw.startswith(b"BEGIN:VCALENDAR") and "text/calendar" in h["content-type"])
            s, js, raw, h = req("GET", "/api/export.csv")
            t.ok("csv download", s == 200 and b"uid,name,aliases" in raw)
    finally:
        srv.shutdown()
        srv.server_close()


def run(root=None):
    t = T()
    rc.set_today(D("2026-12-01"))
    tmp = tempfile.TemporaryDirectory(prefix="radar-selftest-", ignore_cleanup_errors=True)
    try:
        base = Path(tmp.name)
        if root:
            proj = Path(root)
            is_fake = (proj / "FAKE_PROJECT.txt").exists()
            print("Self-test on %s (%s)" % (proj, "fake project" if is_fake else "NOT the fake project: data-specific checks skipped"))
        else:
            proj = make_fake_data.build(base / "fake")
            is_fake = True
            print("Self-test on a fresh fake project in a temporary folder")
        scripts = proj / "site-scraping-scripts"
        before = tree_hash(scripts)
        part_names(t)
        part_dates(t)
        if is_fake:
            part_project(t, base, scripts)
        part_predictions(t, base, scripts)
        part_alerts(t, base, scripts)
        part_ics(t, base, scripts)
        part_server(t, base, scripts, is_fake)
        t.section("10. Read-only databases")
        after = tree_hash(scripts)
        changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        t.ok("every file under site-scraping-scripts is byte-for-byte unchanged (%d files)" % len(before), not changed, changed)
    finally:
        rc.set_today(None)
        tmp.cleanup()
    print("\n%d passed, %d failed" % (t.passed, t.failed))
    return 0 if t.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else None))
