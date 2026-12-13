#!/usr/bin/env python3
"""Offline test suite for Graduate Scheme Radar.

    python server.py --selftest
    python server.py --selftest --root DEST      (DEST built by make_fake_data.py)

No network is used. Temporary data only (or the fake project you point at).
Every expected value below was typed by hand, not produced by the code under
test. The suite also proves that every database it only reads is byte-for-byte
unchanged afterwards.
"""
from __future__ import annotations

import hashlib
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import radar            # noqa: E402
import server           # noqa: E402
import make_fake_data   # noqa: E402

TODAY = date(2026, 7, 1)          # fixed, so date tests never drift


class Results:
    def __init__(self):
        self.passed = 0
        self.failures = []

    def equal(self, name, got, expected):
        if got == expected:
            self.passed += 1
            print("  PASS  %s" % name)
        else:
            self.failures.append(name)
            print("  FAIL  %s\n         got      : %r\n         expected : %r"
                  % (name, got, expected))

    def true(self, name, cond, detail=""):
        if cond:
            self.passed += 1
            print("  PASS  %s" % name)
        else:
            self.failures.append(name)
            print("  FAIL  %s %s" % (name, detail))

    def section(self, title):
        print("\n== %s" % title)


def tree_hash(root: Path):
    """sha256 of every file under root, skipping the radar folder itself."""
    out = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if "radar" in rel.parts:
            continue
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        out[str(rel)] = h.hexdigest()
    return out


# --------------------------------------------------------------------------
# Hand-typed expectations
# --------------------------------------------------------------------------
MATCH_CASES = [
    # company, extra spellings, employer, expected
    ("Deloitte", [], "Deloitte", True),
    ("Deloitte LLP", [], "Deloitte", True),
    ("Deloitte Touche Tohmatsu", [], "Deloitte", True),
    ("Deloitte Consulting Limited", [], "Deloitte", True),
    ("Deloitte", [], "Sage Group", False),
    ("Sage Academy", [], "Sage Group", False),
    ("Sage Group Limited", [], "Sage Group", True),
    ("Sage Group", [], "Sage Group", True),
    ("Capital Banking Group", [], "Capital One", False),
    ("Bank of England plc", [], "Bank of England", True),
    ("England Sports Trust", [], "Bank of England", False),
    ("KPMG LLP", [], "KPMG", True),
    ("KPMG Consulting", [], "KPMG", False),       # conservative: add a spelling
    ("Nationwide Building Society", [], "Nationwide", True),
    ("Nationwide Services Limited", [], "Nationwide", True),
    ("EY", [], "EY", True),
    ("EY Parthenon", [], "EY", False),            # conservative by design
    ("DTT LLP", ["DTT"], "Deloitte", True),       # other spelling
    ("Barclays Wealth", [], "Barclays", True),
    ("_unknown_", [], "Deloitte", False),
    ("", [], "Deloitte", False),
    (None, [], "Deloitte", False),
]

DATE_CASES = [
    ("", None),
    ("_unknown_", None),
    ("not a date", None),
    ("2026-13-45", None),
    ("15/07/2026", None),
    ("2026-07-15", date(2026, 7, 15)),
    ("2026-07-15T09:00:00", date(2026, 7, 15)),
    (" 2026-12-01 ", date(2026, 12, 1)),
]

GUARD_CASES = [
    # headers, mutating, expect_reject
    ({"Host": "127.0.0.1:8620"}, False, False),
    ({"Host": "evil.example:8620"}, False, True),
    ({"Host": "localhost:8620"}, False, False),
    ({"Host": "127.0.0.1:8620", "Origin": "http://127.0.0.1:8620"}, True, False),
    ({"Host": "127.0.0.1:8620", "Origin": "http://localhost:8620"}, True, False),
    ({"Host": "127.0.0.1:8620", "Origin": "http://evil.example"}, True, True),
    ({"Host": "127.0.0.1:8620", "Origin": "http://127.0.0.1:8600"}, True, True),
    ({"Host": "127.0.0.1:8620", "Sec-Fetch-Site": "cross-site"}, True, True),
    ({"Host": "127.0.0.1:8620", "Sec-Fetch-Site": "same-origin"}, True, False),
    ({"Host": "127.0.0.1:8620", "Referer": "http://evil.example/x"}, True, True),
    ({"Host": "127.0.0.1:8620",
      "Referer": "http://127.0.0.1:8620/#matches"}, True, False),
    ({"Host": "127.0.0.1:8620"}, True, False),
]

EMPLOYERS = [
    ("Deloitte", "Accountancy", ["DTT"]),
    ("Sage Group", "Technology", []),
    ("Bank of England", "Regulator", []),
    ("KPMG", "Accountancy", []),
    ("Institute for Government", "Think tank", []),
    ("Lloyds Banking Group", "Bank", []),
]

# employer, scheme, cycle, opens, closes, manual stage, notes
SCHEMES = [
    ("Deloitte", "Graduate Programme", 2024, "2024-07-15", "2024-08-30", "", ""),
    ("Deloitte", "Graduate Programme", 2025, "2025-07-10", "2025-09-05", "", ""),
    ("Deloitte", "Graduate Programme", 2026, "2026-07-20", "2026-09-10", "", ""),
    ("KPMG", "Graduate Programme", 2026, "2026-06-01", "2026-07-05", "", ""),
    ("Bank of England", "Graduate Programme", 2026, "2026-01-05",
     "2026-06-01", "", ""),
    ("Bank of England", "Economist Scheme", 2027, "2027-01-04",
     "2027-03-31", "", ""),
    ("Institute for Government", "Research Assistant", 2026, "", "", "", ""),
    ("Lloyds Banking Group", "Graduate Programme", 2026, "2026-08-03",
     "2026-10-01", "applied", ""),
    ("Lloyds Banking Group", "Industrial Placement", 2026, "2026-06-15",
     "2026-11-20", "", ""),
    ("Sage Group", "Graduate Scheme", 2026, "2026-06-01", "2026-07-06", "",
     "Offer, if any; reply by Fri"),
]

# employer + cycle year -> expected stage at TODAY
STAGE_CASES = [
    ("Deloitte", 2026, "not open"),
    ("Deloitte", 2024, "closed"),
    ("Deloitte", 2025, "closed"),
    ("KPMG", 2026, "closing soon"),
    ("Bank of England", 2026, "closed"),
    ("Bank of England", 2027, "not open"),
    ("Institute for Government", 2026, "no dates"),
    ("Lloyds Banking Group", 2026, "applied"),     # manual stage wins
    ("Sage Group", 2026, "closing soon"),
]


def run(root=None):
    res = Results()
    tmp = None

    if root:
        scripts = Path(root).expanduser().resolve() / "site-scraping-scripts"
        if not (scripts / make_fake_data.MARKER).exists():
            print("REFUSING: %s does not look like a fake project (no %s)."
                  % (scripts, make_fake_data.MARKER))
            print("Build one first:  python make_fake_data.py %s" % root)
            return 2
    else:
        tmp = Path(tempfile.mkdtemp(prefix="radar-selftest-"))
        make_fake_data.build(tmp)
        scripts = tmp / "site-scraping-scripts"

    radar_dir = scripts / "radar"
    print("Graduate Scheme Radar selftest")
    print("  project : %s" % scripts)

    # ---------------------------------------------------------- 1. matching
    res.section("employer name matching (look-alikes must not match)")
    for company, spellings, employer, expected in MATCH_CASES:
        got = radar.name_matches(company, [employer] + spellings)
        res.equal("'%s' vs employer '%s' -> %s" %
                  (company, employer, expected), got, expected)

    # -------------------------------------------------------- 2. date values
    res.section("date handling: unknown, malformed, never guessed")
    for value, expected in DATE_CASES:
        res.equal("parse_date(%r)" % value, radar.parse_date(value), expected)
    res.equal("unknown company never matches", radar.clean("_unknown_"), "")

    # ----------------------------------------------------- 3. request guard
    res.section("Host / Origin guard")
    for headers, mutating, reject in GUARD_CASES:
        err = server.check_request(headers, 8620, mutating)
        res.equal("%s mutating=%s -> %s" %
                  (headers, mutating, "reject" if reject else "allow"),
                  bool(err), reject)

    # --------------------------------------------------------- 4. fixtures
    res.section("fixture: fake project, watchlist, first check")
    before = tree_hash(scripts)
    res.true("fake project has files to protect", len(before) >= 12,
             "(found %d)" % len(before))

    store = radar.Store(radar_dir)
    for name, sector, spellings in EMPLOYERS:
        store.add_employer(name, sector=sector, spellings=spellings)
    emp_ids = {e["name"]: e["id"] for e in store.employers()}
    for emp, name, cyc, opens, closes, stage, notes in SCHEMES:
        store.add_scheme(emp_ids[emp], name=name, cycle_year=cyc, opens=opens,
                         closes=closes, stage=stage, notes=notes)

    r1 = radar.run_check(scripts, store, today=TODAY)
    res.equal("first check reports 8 new matches", len(r1["new_matches"]), 8)
    res.equal("first check reads 19 adverts in total", r1["checked"], 19)
    res.equal("first check raises 2 alerts (KPMG + Sage closing)",
              len(r1["alerts"]), 2)
    alert_text = " | ".join(a["text"] for a in r1["alerts"])
    res.true("alert text names KPMG", "KPMG" in alert_text, alert_text)
    res.true("alert text names Sage Group", "Sage Group" in alert_text,
             alert_text)
    by_label = {s["label"]: s["status"] for s in r1["sources"]}
    res.equal("Indeed scanned", by_label.get("Indeed"), "ok")
    res.equal("LinkedIn scanned", by_label.get("LinkedIn"), "ok")
    res.equal("jooble reported as not found", by_label.get("Jooble (website)"),
              "not found")
    res.equal("eFinancialCareers (not in radar's list) also scanned",
              by_label.get("eFinancialCareers"), "ok")
    res.true("new matches include a colon job id",
             any("greenhouse:acme:" in m["job_key"] for m in r1["new_matches"]),
             str([m["job_key"] for m in r1["new_matches"]]))
    res.true("new matches include the markup title",
             any("<b>Graduate</b>" in m["title"] for m in r1["new_matches"]))
    res.true("look-alike 'Sage Academy' produced no match",
             not any("Sage Academy" in (m["company"] or "")
                     for m in r1["new_matches"]))

    # ------------------------------------------------- 5. nothing old again
    res.section("second and third checks report only what is new")
    r2 = radar.run_check(scripts, store, today=TODAY)
    res.equal("second check reports nothing old", len(r2["new_matches"]), 0)
    res.equal("second check raises no repeat alerts", len(r2["alerts"]), 0)

    store.set_match_status("indeed:1001", "confirmed")
    store.set_match_status("indeed:1004", "rejected")
    r3 = radar.run_check(scripts, store, today=TODAY)
    res.equal("third check still reports nothing", len(r3["new_matches"]), 0)
    statuses = {m["job_key"]: m["status"] for m in store.matches()}
    res.equal("confirmed match stays confirmed", statuses.get("indeed:1001"),
              "confirmed")
    res.equal("rejected match stays rejected", statuses.get("indeed:1004"),
              "rejected")
    res.equal("rejected match is not re-reported",
              "indeed:1004" in [m["job_key"] for m in r3["new_matches"]], False)

    # -------------------------------------------------------------- 6. stage
    res.section("stage from dates (manual stage, closed, unknown)")
    schemes = store.schemes()
    for emp, cyc, expected in STAGE_CASES:
        row = next(s for s in schemes
                   if s["employer"] == emp and s["cycle_year"] == cyc
                   and (emp != "Lloyds Banking Group" or True))
        if emp == "Lloyds Banking Group":
            # two schemes for Lloyds; the manual 'applied' one is the programme
            row = next(s for s in schemes
                       if s["employer"] == emp and s["cycle_year"] == cyc
                       and s["name"] == "Graduate Programme")
        got = radar.compute_stage(row, TODAY)[0]
        res.equal("%s %s -> %s" % (emp, cyc, expected), got, expected)

    # a scheme with no dates must never be shown as open or closed
    igfg = next(s for s in schemes if s["employer"] == "Institute for Government")
    res.equal("unknown dates stage", radar.compute_stage(igfg, TODAY)[0],
              "no dates")
    res.equal("unknown dates have no estimate",
              radar.scheme_estimate(igfg, schemes, TODAY)["open"], "")

    # ---------------------------------------------------------- 7. estimates
    res.section("estimates: labelled, evidenced, never a fact")
    dell = next(s for s in schemes if s["employer"] == "Deloitte"
                and s["cycle_year"] == 2026)
    est_d = radar.scheme_estimate(dell, schemes, TODAY)
    res.equal("3 cycles are enough for an estimate", est_d["enough"], True)
    res.equal("estimate label is always 'estimate'", est_d["label"], "estimate")
    res.equal("next opening is the median of recorded cycles, in 2027",
              est_d["open"], "2027-07-15")
    res.equal("next closing is the median of recorded cycles, in 2027",
              est_d["close"], "2027-09-05")
    res.equal("estimate evidence lists 3 cycles",
              est_d["evidence"]["cycles"], 3)
    res.equal("estimate evidence lists the cycle years",
              est_d["evidence"]["years"], [2024, 2025, 2026])
    res.true("estimate text says ESTIMATE",
             "ESTIMATE" in radar.estimate_explanation(est_d))
    res.equal("estimate date is not one of the recorded dates",
              est_d["open"] in ["2024-07-15", "2025-07-10", "2026-07-20"],
              False)
    res.equal("recorded opening date was not overwritten",
              dell["opens"], "2026-07-20")

    kpmg = next(s for s in schemes if s["employer"] == "KPMG")
    est_k = radar.scheme_estimate(kpmg, schemes, TODAY)
    res.equal("one cycle is never an estimate", est_k["enough"], False)
    res.equal("one cycle produces no date", est_k["open"], "")
    txt = radar.estimate_explanation(est_k).lower()
    res.true("one cycle says so plainly",
             "not enough evidence" in txt and "one cycle is not a pattern" in txt,
             txt)

    # ---------------------------------------------------------------- 8. ics
    res.section("calendar file: stable ids, alarms, escaping")
    ics1 = radar.build_ics(schemes, today=TODAY)
    ics2 = radar.build_ics(schemes, today=TODAY)
    uids1 = re.findall(r"^UID:(.+)$", ics1, re.M)
    uids2 = re.findall(r"^UID:(.+)$", ics2, re.M)
    res.equal("uid count", len(uids1), 19)
    res.equal("all uids unique", len(set(uids1)), 19)
    res.equal("uids are stable across rebuilds", uids1, uids2)
    res.true("every uid looks like radar.scheme.N.cycle.kind@radar.local",
             all(re.match(r"^radar\.scheme\.\d+\.\d{4}\."
                          r"(open|close|estopen)@radar\.local$", u)
                 for u in uids1), str(uids1[:3]))
    res.true("file opens with VCALENDAR", ics1.startswith("BEGIN:VCALENDAR"))
    res.equal("event count", ics1.count("BEGIN:VEVENT"), 19)
    res.true("closing events carry alarms",
             "TRIGGER:-P1D" in ics1 and "TRIGGER:-P14D" in ics1)
    res.true("estimate events are labelled",
             "[estimate]" in ics1 and "ESTIMATE" in ics1)
    res.equal("re-importing cannot duplicate an event",
              len(uids1) == len(set(uids1)), True)
    unfolded = ics1.replace("\r\n ", "")
    res.true("punctuation in notes is escaped",
             "Offer\\, if any\\; reply by Fri" in unfolded, unfolded[:200])
    res.equal("import twice keeps the same uids",
              radar.build_ics(schemes, today=TODAY).count("BEGIN:VEVENT"), 19)

    # -------------------------------------------------------- 9. summary/api
    res.section("Mission Control summary + page state")
    cards = radar.summary_cards(store, today=TODAY)["cards"]
    res.equal("three cards", len(cards), 3)
    res.equal("card titles", [c["title"] for c in cards],
              ["New matches", "Closing soon", "Opening soon"])
    res.equal("new matches card counts only unconfirmed",
              cards[0]["value"], "6")
    res.equal("closing soon card", cards[1]["value"], "2")
    res.equal("card paths are local", [c["path"] for c in cards],
              ["/#/matches", "/#/year", "/#/year"])

    state = radar.build_state(scripts, store, today=TODAY)
    res.equal("state today", state["today"], "2026-07-01")
    res.equal("proposed count", state["counts"]["proposed"], 6)
    res.equal("confirmed count", state["counts"]["confirmed"], 1)
    res.equal("rejected match is remembered", 
              sum(1 for m in state["matches"] if m["status"] == "rejected"), 1)
    res.equal("employers on the watchlist", state["counts"]["employers"], 6)
    res.equal("one deadline clash (KPMG 5 Jul vs Sage 6 Jul)",
              len(state["clashes"]), 1)
    res.equal("clash is one day apart", state["clashes"][0]["days"], 1)
    res.true("markup is carried as text, not stripped",
             any("<b>Graduate</b>" in (m["title"] or "")
                 for m in state["matches"]))
    res.true("score reasons are plain English",
             any("'graduat*' in title" in (m["reason"] or "")
                 for m in state["matches"]))
    dup = [m for m in state["matches"] if m["job_key"] == "indeed:1008"]
    res.equal("duplicate advert flagged for hiding",
              bool(dup) and dup[0].get("dup"), True)
    unscored = [m for m in state["matches"]
                if m["job_key"] == "indeed:greenhouse:acme:4940752101"]
    res.equal("job with no score is not shown as scored",
              bool(unscored) and unscored[0].get("score") in (None, 0), True)
    res.true("shortlist from LABEL-based table is seen",
             any(m["job_key"] == "indeed:1001" and m.get("shortlisted")
                 for m in state["matches"]))

    # ------------------------------------------------------ 10. applied desk
    res.section("applications tracked elsewhere")
    store.set_match_status("indeed:1007", "confirmed")
    state2 = radar.build_state(scripts, store, today=TODAY)
    dell_rows = [s for s in state2["schemes"] if s["employer_name"] == "Deloitte"]
    res.true("confirming the applied advert marks the employer applied",
             all(s["stage"] == "applied" for s in dell_rows),
             str([(s["cycle_year"], s["stage"]) for s in dell_rows]))
    res.equal("confirmed count after confirming",
              state2["counts"]["confirmed"], 2)

    # -------------------------------------------------------- 11. read-only
    res.section("every database we only read is byte-for-byte unchanged")
    store.close()
    after = tree_hash(scripts)
    changed = [k for k in before if after.get(k) != before[k]]
    gone = [k for k in before if k not in after]
    new = [k for k in after if k not in before]
    res.equal("no file changed", changed, [])
    res.equal("no file vanished", gone, [])
    res.equal("no file appeared outside radar/", new, [])
    res.equal("file count checked", len(before), len(after))
    res.equal("every fake-project file was protected", len(before), 14)

    # ------------------------------------------------------------- summary
    print("\n%d passed, %d failed" % (res.passed, len(res.failures)))
    if res.failures:
        print("FAILED: " + ", ".join(res.failures))
        if tmp:
            print("temp project kept for inspection: %s" % tmp)
        return 1
    if tmp:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(run())
