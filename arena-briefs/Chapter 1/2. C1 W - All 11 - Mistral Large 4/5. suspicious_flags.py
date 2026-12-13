"""
=====================================================================
PIECE 1.5  -  CHAPTER 1: FINDING
REQUIREMENT: Flag (never delete) jobs that look like ghost jobs, scams or reposts; write the flags as JSON into jobs_merged.flags.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python suspicious_flags.py --demo     |     python suspicious_flags.py --selftest
Depends on: 1.1 (normalise.py) for the possible_repost check; tiny fallback if missing
=====================================================================
"""

import json
import re
import sqlite3
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

UNKNOWN = "_unknown_"

try:
    from normalise import norm_company, norm_title
except ImportError:
    print("NOTE: normalise.py not found; using tiny fallback normalisers.")
    def norm_company(t):
        if not t or t == UNKNOWN:
            return ""
        t = re.sub(r"[^\w\s-]", " ", str(t).lower())
        return " ".join(w for w in t.split()
                       if w not in {"ltd", "limited", "plc", "llp", "llc", "inc",
                                    "corp", "corporation", "co", "uk", "group", "holdings"})
    def norm_title(t):
        if not t or t == UNKNOWN:
            return ""
        t = re.sub(r"[()\[\]]", " ", str(t).lower())
        return re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", " ", t)).strip()

TODAY = date.today()

# ---------------- easy-to-edit word lists ----------------
PAY_TO_APPLY_PHRASES = ["registration fee", "pay a fee", "training fee",
                        "deposit required", "send money", "buy equipment"]
URGENT_WORDS = ["urgent", "immediate start", "no experience", "apply now",
                "guaranteed", "limited places"]
FREE_EMAIL_DOMAINS = ["gmail.com", "hotmail.com", "yahoo.com", "outlook.com",
                      "aol.com", "icloud.com", "proton.me", "mail.com"]
AGENCY_WORDS = ["recruitment", "resourcing", "staffing", "talent",
                "search & selection", "search and selection"]
GRAD_WORDS = ["graduate", "intern", "trainee", "assistant"]  # for too_good_pay


def _text(job, field):
    """Field as plain text; _unknown_ counts as empty."""
    v = job.get(field) or ""
    return "" if v == UNKNOWN else str(v)


def _gbp_figures(text):
    """All £ figures in a text as floats."""
    return [float(m.replace(",", ""))
            for m in re.findall(r"£\s*([\d,]+(?:\.\d+)?)", text)]


# ------- each flag is its own small function with a docstring -------
# Each returns a short "why" string, or None if the flag does not apply.

def flag_no_company(job):
    """no_company: company is _unknown_ or empty."""
    if _text(job, "company").strip() == "":
        return "company is _unknown_/empty"
    return None


def flag_no_apply_link(job):
    """no_apply_link: no apply_url."""
    if _text(job, "apply_url").strip() == "":
        return "no apply link"
    return None


def flag_vague_description(job):
    """vague_description: description unknown, or under 200 chars while marked full."""
    d = _text(job, "description")
    if d == "" or (len(d) < 200 and int(job.get("full_description") or 0) == 1):
        return f"description _unknown_ or only {len(d)} chars with full_description=1"
    return None


def flag_pay_to_apply(job):
    """pay_to_apply: description/title asks for money to apply."""
    t = (_text(job, "title") + " " + _text(job, "description")).lower()
    for phrase in PAY_TO_APPLY_PHRASES:
        if phrase in t:
            return f"contains '{phrase}'"
    return None


def flag_too_good_pay(job):
    """too_good_pay: >£150k in a graduate/intern/trainee/assistant title, or
    'earn up to £X' per week/day over £1,000. A high-paying non-graduate role
    (e.g. a hedge fund job) must NOT be flagged."""
    title = _text(job, "title").lower()
    salary = _text(job, "salary")
    blob = salary + " " + _text(job, "description")
    if any(w in title for w in GRAD_WORDS):
        if any(f > 150000 for f in _gbp_figures(blob)):
            return f"figure above £150,000 in a '{title.strip()}' role"
    m = re.search(r"earn up to £\s*([\d,]+)", blob.lower())
    if m and ("per week" in blob.lower() or "per day" in blob.lower()):
        if float(m.group(1).replace(",", "")) > 1000:
            return f"'earn up to £{m.group(1)}' per week/day over £1,000"
    return None


def flag_personal_contact_only(job):
    """personal_contact_only: the only contact is a free email
    (gmail/hotmail/yahoo/outlook...) or a WhatsApp/Telegram number."""
    desc = _text(job, "description")
    if _text(job, "apply_url").strip():
        return None  # there is a proper apply link, so not "contact only"
    emails = re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", desc)
    wa_tg = ("whatsapp" in desc.lower()) or ("telegram" in desc.lower())
    if emails and all(e.lower().split("@")[1] in FREE_EMAIL_DOMAINS for e in emails):
        return f"only contact is free email(s): {', '.join(emails)}"
    if wa_tg and not emails:
        return "only contact is WhatsApp/Telegram"
    return None


def flag_urgent_hiring_spam(job):
    """urgent_hiring_spam: 3+ of the spam phrases appear."""
    t = (_text(job, "title") + " " + _text(job, "description")).lower()
    hits = [w for w in URGENT_WORDS if w in t]
    if len(hits) >= 3:
        return f"{len(hits)} spam words: {', '.join(hits)}"
    return None


def flag_possible_repost(job, history):
    """possible_repost: same normalised company+title was first seen more than
    60 days ago and has appeared as at least 3 separate merged_ids.
    history = list of past job dicts with keys company, title, first_seen, merged_id."""
    if not history:
        return None
    nc, nt = norm_company(job.get("company")), norm_title(job.get("title"))
    if not nc or not nt:
        return None
    cutoff = (TODAY - timedelta(days=60)).isoformat()
    mids = set()
    oldest = None
    for h in history:
        if h.get("merged_id") == job.get("merged_id"):
            continue
        if norm_company(h.get("company")) == nc and norm_title(h.get("title")) == nt:
            fs = h.get("first_seen") or ""
            if fs and fs < cutoff:
                mids.add(h.get("merged_id"))
                oldest = fs if oldest is None else min(oldest, fs)
    if len(mids) >= 3:
        return (f"same company+title first seen {oldest} (>60 days ago) "
                f"as {len(mids)} separate merged_ids")
    return None


def flag_very_old(job):
    """very_old: posted more than 120 days ago and not marked closed."""
    pd_ = _text(job, "posted_date")
    if not pd_ or (job.get("status") or "") == "closed":
        return None
    try:
        days = (TODAY - date.fromisoformat(pd_)).days
    except ValueError:
        return None
    if days > 120:
        return f"posted {pd_}, {days} days ago, not closed"
    return None


def flag_closing_date_passed(job):
    """closing_date_passed: closing date in the past but status not closed."""
    cd = _text(job, "closing_date")
    if cd and cd < TODAY.isoformat() and (job.get("status") or "") != "closed":
        return f"closing_date {cd} is past but status is not 'closed'"
    return None


def flag_agency_listing(job):
    """agency_listing: company name looks like a recruitment agency.
    Informational only - shown in a different colour on the page."""
    c = _text(job, "company").lower()
    for w in AGENCY_WORDS:
        if w in c:
            return f"company name contains '{w}' (informational)"
    return None


# (flag name, function) - function(job, history) -> reason string or None
FLAG_FUNCS = [
    ("no_company", lambda j, h: flag_no_company(j)),
    ("no_apply_link", lambda j, h: flag_no_apply_link(j)),
    ("vague_description", lambda j, h: flag_vague_description(j)),
    ("pay_to_apply", lambda j, h: flag_pay_to_apply(j)),
    ("too_good_pay", lambda j, h: flag_too_good_pay(j)),
    ("personal_contact_only", lambda j, h: flag_personal_contact_only(j)),
    ("urgent_hiring_spam", lambda j, h: flag_urgent_hiring_spam(j)),
    ("possible_repost", flag_possible_repost),
    ("very_old", lambda j, h: flag_very_old(j)),
    ("closing_date_passed", lambda j, h: flag_closing_date_passed(j)),
    ("agency_listing", lambda j, h: flag_agency_listing(j)),
]


def explain_flags(job, history=None):
    """dict of flag name -> short reason, for a human to read."""
    out = {}
    for name, fn in FLAG_FUNCS:
        why = fn(job, history)
        if why:
            out[name] = why
    return out


def flag_job(job, history=None):
    """Just the list of flag names. NEVER deletes or hides anything."""
    return list(explain_flags(job, history).keys())


def apply_flags_to_db(db_path):
    """Write flags as a JSON list into jobs_merged.flags. Nothing is deleted."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT merged_id, title, company, location, salary, description, "
                        "posted_date, closing_date, apply_url, status, full_description "
                        "FROM jobs_merged").fetchall()
    flagged = 0
    with conn:
        for r in rows:
            job = dict(r)
            flags = flag_job(job)
            if flags:
                flagged += 1
            conn.execute("UPDATE jobs_merged SET flags=? WHERE merged_id=?",
                         (json.dumps(flags), job["merged_id"]))
    print(f"flagged {flagged} of {len(rows)} jobs; flags written as JSON, nothing deleted")
    conn.close()


def _base_job(**over):
    """A clean, ordinary job; tests override fields with **over."""
    j = {"title": "Graduate Analyst", "company": "Barclays", "location": "London",
         "salary": "£35,000", "description": "A proper, reasonably long job description. " * 10,
         "apply_url": "https://apply.example.com/1", "posted_date": TODAY.isoformat(),
         "closing_date": "", "status": "open", "full_description": 1, "merged_id": "m0"}
    j.update(over)
    return j


def demo():
    """15 fake jobs: one per flag plus clean ones. Prints a table."""
    print("=== PIECE 1.5 DEMO (suspicious_flags.py) ===")
    old = (TODAY - timedelta(days=200)).isoformat()
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    history = [{"merged_id": f"old{i}", "company": "Barclays", "title": "Graduate Analyst",
                "first_seen": "2025-01-01"} for i in range(3)]
    jobs = [
        _base_job(),                                                            # clean
        _base_job(company="_unknown_"),                                         # no_company
        _base_job(apply_url=""),                                                # no_apply_link
        _base_job(description="short", full_description=1),                     # vague_description
        _base_job(description=_base_job()["description"] + " A small registration fee is required."),
        _base_job(title="Graduate Trader", salary="£200,000"),                  # too_good_pay
        _base_job(title="Sales Assistant", salary="earn up to £2,000 per week"),# too_good_pay
        _base_job(apply_url="", description="Contact bob@gmail.com for details."),  # personal_contact_only
        _base_job(description="urgent! immediate start, no experience needed, apply now, guaranteed"),
        _base_job(merged_id="m99"),                                             # possible_repost (history)
        _base_job(posted_date=old),                                             # very_old
        _base_job(closing_date=yesterday),                                      # closing_date_passed
        _base_job(company="ABC Recruitment Ltd"),                               # agency_listing
        _base_job(title="Quantitative Researcher", salary="£200,000"),         # clean: NOT too_good_pay
        _base_job(closing_date=(TODAY + timedelta(days=10)).isoformat()),       # clean: future closing
    ]
    for j in jobs:
        ex = explain_flags(j, history)
        print(f"- {j['title']:<28} | {j['company']:<22} | flags: {list(ex.keys())}")
        for k, v in ex.items():
            print(f"      {k}: {v}")
    # also show the database command on a tiny fake merged.sqlite
    tmp = Path(tempfile.mkdtemp(prefix="piece15_demo_"))
    db = tmp / "merged.sqlite"
    conn = sqlite3.connect(db)
    conn.execute("""CREATE TABLE jobs_merged(merged_id TEXT PRIMARY KEY, title TEXT,
        company TEXT, location TEXT, salary TEXT, description TEXT, posted_date TEXT,
        closing_date TEXT, apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT,
        closed_on TEXT, source_count INTEGER, full_description INTEGER, flags TEXT)""")
    with conn:
        for i, j in enumerate(jobs[:3]):
            conn.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (f"m{i}", j["title"], j["company"], j["location"], j["salary"],
                          j["description"], j["posted_date"], j["closing_date"],
                          j["apply_url"], "2026-01-01", "2026-01-01", j["status"], "",
                          1, j["full_description"], "[]"))
    conn.close()
    apply_flags_to_db(db)


def selftest():
    old = (TODAY - timedelta(days=200)).isoformat()
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    future = (TODAY + timedelta(days=10)).isoformat()
    history = [{"merged_id": f"old{i}", "company": "Barclays", "title": "Graduate Analyst",
                "first_seen": "2025-01-01"} for i in range(3)]
    clean = _base_job()
    assert flag_job(clean) == [], "clean job must get no flags"
    assert "no_company" in flag_job(_base_job(company="_unknown_"))
    assert "no_apply_link" in flag_job(_base_job(apply_url=""))
    assert "vague_description" in flag_job(_base_job(description="short", full_description=1))
    assert "pay_to_apply" in flag_job(_base_job(description="pay a fee to apply"))
    assert "too_good_pay" in flag_job(_base_job(title="Graduate Trader", salary="£200,000"))
    assert "too_good_pay" in flag_job(_base_job(title="Sales Assistant", salary="earn up to £2,000 per week"))
    # a legitimate high-paying NON-graduate role must NOT be flagged
    hf = flag_job(_base_job(title="Quantitative Researcher", salary="£200,000"))
    assert "too_good_pay" not in hf
    assert "personal_contact_only" in flag_job(_base_job(apply_url="", description="mail bob@gmail.com"))
    # but the same gmail contact is fine when a real apply link exists
    assert "personal_contact_only" not in flag_job(_base_job(description="mail bob@gmail.com"))
    assert "urgent_hiring_spam" in flag_job(_base_job(
        description="urgent, immediate start, no experience, apply now, guaranteed"))
    assert "possible_repost" in flag_job(_base_job(merged_id="new"), history)
    assert "very_old" in flag_job(_base_job(posted_date=old))
    assert "very_old" not in flag_job(_base_job(posted_date=old, status="closed"))
    assert "closing_date_passed" in flag_job(_base_job(closing_date=yesterday))
    assert "closing_date_passed" not in flag_job(_base_job(closing_date=future))
    assert "agency_listing" in flag_job(_base_job(company="ABC Recruitment Ltd"))
    # explain_flags gives reasons
    ex = explain_flags(_base_job(company="_unknown_"))
    assert ex["no_company"].startswith("company is")
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        db = Path(__file__).resolve().parent / "merged.sqlite"
        apply_flags_to_db(db)
        print("Flags written to merged.sqlite. Use --demo/--selftest for fake data.")
