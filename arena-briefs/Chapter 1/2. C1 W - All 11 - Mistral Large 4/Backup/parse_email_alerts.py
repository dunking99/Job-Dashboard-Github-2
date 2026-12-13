"""
=====================================================================
PIECE 1.11  -  CHAPTER 1: FINDING
REQUIREMENT: Turn saved job-alert emails (.eml files in a folder) into job rows in email_alerts.sqlite - a safety net for sites we cannot scrape. Files only: no email login, no network.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python parse_email_alerts.py --demo     |     python parse_email_alerts.py --selftest
Depends on: nothing (Python standard library only)
=====================================================================
"""

import base64
import hashlib
import quopri
import re
import sqlite3
import sys
import tempfile
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

UNKNOWN = "_unknown_"

# link texts that are never job titles
NOT_A_TITLE = ["unsubscribe", "view all", "manage", "privacy", "view in browser",
               "email preferences", "terms", "click here"]
# query parameters that may already contain the real URL inside a tracking link
TRACK_KEYS = ("url", "u", "link", "target", "dest", "destination")

JOBS_SCHEMA = """CREATE TABLE IF NOT EXISTS jobs(
    job_id TEXT, source TEXT, title TEXT, company TEXT, location TEXT,
    salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
    job_url TEXT, apply_url TEXT, raw_record TEXT, PRIMARY KEY(source, job_id))"""


def unwrap_tracking(url):
    """Unwrap a tracking redirect ONLY by reading a real URL that is already
    inside a query parameter (url=, u=, ...). We NEVER visit the link."""
    try:
        q = parse_qs(urlparse(url).query)
    except Exception:
        return url
    for key in TRACK_KEYS:
        if key in q and q[key] and q[key][0].startswith("http"):
            return unquote(q[key][0])
    return url


def looks_like_title(text):
    """3 to 15 words, and not an unsubscribe/manage-style link text."""
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text or text.lower().startswith("http"):
        return False
    low = text.lower()
    if any(w in low for w in NOT_A_TITLE):
        return False
    return 3 <= len(text.split()) <= 15


def _get_parts(msg):
    """Return (html_text, plain_text) from a parsed email, handling
    multipart/alternative, quoted-printable, base64 and odd encodings."""
    html_part = plain_part = ""
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if "attachment" in disp:
                continue
            if ctype == "text/html":
                html_part = part.get_content()
            elif ctype == "text/plain" and not plain_part:
                plain_part = part.get_content()
    else:
        body = msg.get_content()
        if msg.get_content_type() == "text/html":
            html_part = body
        else:
            plain_part = body
    return html_part or "", plain_part or ""


ANCHOR_RE = re.compile(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
                       re.IGNORECASE | re.DOTALL)


def _strip_tags(s):
    return re.sub(r"<[^>]+>", " ", s or "")


def extract_jobs(html_text, plain_text):
    """Find job links in an email body. Company/location are read from nearby
    'Title - Company - Location' or 'Title at Company, Location' patterns.
    Anything unknown stays _unknown_ - we never guess."""
    jobs = []
    seen = set()
    full_text = _strip_tags(html_text) + "\n" + plain_text
    # HTML anchors whose text looks like a job title
    for m in ANCHOR_RE.finditer(html_text):
        url_raw = m.group(1).strip()
        text = re.sub(r"\s+", " ", _strip_tags(m.group(2))).strip()
        if not looks_like_title(text):
            continue
        url = unwrap_tracking(url_raw)
        if urlparse(url).scheme not in ("http", "https") or url in seen:
            continue
        seen.add(url)
        title, company, location = text, UNKNOWN, UNKNOWN
        esc = re.escape(text)
        m2 = re.search(esc + r"\s+-\s+([^-\n]{2,60})\s+-\s+([^\n]{2,60})", full_text)
        if m2:
            company, location = m2.group(1).strip(), m2.group(2).strip()
        else:
            m3 = re.search(esc + r"\s+at\s+([^,\n]{2,60}),\s*([^\n]{2,60})", full_text)
            if m3:
                company, location = m3.group(1).strip(), m3.group(2).strip()
        jobs.append({"title": title, "company": company, "location": location, "url": url})
    # plain-text-only emails: a title line followed by a URL line
    if not jobs and plain_text:
        prev_label = ""
        for line in plain_text.splitlines():
            line = line.strip()
            if not line:
                continue
            m = re.search(r"(https?://\S+)", line)
            if m:
                url = unwrap_tracking(m.group(1).rstrip(".,);"))
                label = re.sub(r"https?://\S+", "", line).strip(" -|:\t")
                if not looks_like_title(label):
                    label = prev_label
                if looks_like_title(label) and urlparse(url).scheme in ("http", "https") \
                        and url not in seen:
                    seen.add(url)
                    jobs.append({"title": label, "company": UNKNOWN,
                                 "location": UNKNOWN, "url": url})
                prev_label = ""
            elif looks_like_title(line):
                prev_label = line
    return jobs


def parse_folder(folder, out_db="email_alerts.sqlite"):
    """Parse every .eml in `folder` into `out_db`. Re-running never duplicates
    (job_id = hash of the link, INSERT OR IGNORE)."""
    folder = Path(folder)
    out_db = Path(out_db)
    conn = sqlite3.connect(out_db)
    conn.execute(JOBS_SCHEMA)
    conn.execute("""CREATE TABLE IF NOT EXISTS email_files(
        filename TEXT PRIMARY KEY, sender TEXT, subject TEXT, date TEXT, jobs_found INTEGER)""")
    parser = BytesParser(policy=policy.default)
    emails_read = 0
    total_jobs = 0
    no_jobs = []
    for eml in sorted(folder.glob("*.eml")):
        msg = parser.parsebytes(eml.read_bytes())
        emails_read += 1
        subject = str(msg.get("Subject") or "")
        sender = str(msg.get("From") or "")
        date_hdr = str(msg.get("Date") or "")
        try:
            posted = parsedate_to_datetime(date_hdr).date().isoformat()
        except Exception:
            posted = ""
        html_text, plain_text = _get_parts(msg)
        jobs = extract_jobs(html_text, plain_text)
        total_jobs += len(jobs)
        if not jobs:
            no_jobs.append(subject or eml.name)
        with conn:
            for j in jobs:
                job_id = hashlib.sha1(j["url"].encode("utf-8")).hexdigest()[:16]
                conn.execute("INSERT OR IGNORE INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                             (job_id, "email", j["title"], j["company"], j["location"],
                              UNKNOWN, UNKNOWN, posted, "", j["url"], j["url"], subject))
            conn.execute("INSERT OR REPLACE INTO email_files VALUES (?,?,?,?,?)",
                         (eml.name, sender, subject, posted, len(jobs)))
    print(f"emails read: {emails_read}, jobs found: {total_jobs}")
    if no_jobs:
        print("emails with no jobs found (subjects): " + "; ".join(no_jobs))
    print(f"written to {out_db}")
    conn.close()
    return total_jobs


# ------------------------------------------------------------------
# demo / selftest: write five fake .eml files in different styles
# ------------------------------------------------------------------
_EML_HTML = """From: alerts@jobsite.example.invalid
To: alex@example.invalid
Subject: 3 new graduate jobs today
Date: Mon, 05 Jan 2026 09:00:00 +0000
MIME-Version: 1.0
Content-Type: text/html; charset="utf-8"

<html><body>
<p>Graduate Analyst - Barclays - London</p>
<a href="https://tracker.example.invalid/click?url=https%3A%2F%2Fjobs.example.invalid%2Fapply%2F1">Graduate Analyst</a>
<p>Analyst at Acme Corp, Manchester</p>
<a href="https://jobs.example.invalid/apply/2">Analyst</a>
<a href="https://jobs.example.invalid/unsubscribe">Unsubscribe</a>
</body></html>
"""

_EML_PLAIN = """From: alerts@other.example.invalid
To: alex@example.invalid
Subject: New jobs for you
Date: Tue, 06 Jan 2026 10:00:00 +0000
MIME-Version: 1.0
Content-Type: text/plain; charset="utf-8"

Software Engineer Graduate
https://jobs.example.invalid/apply/3

Data Analyst
https://jobs.example.invalid/apply/4
"""

_EML_QP = """From: alerts@qp.example.invalid
To: alex@example.invalid
Subject: Quoted printable alert
Date: Wed, 07 Jan 2026 11:00:00 +0000
MIME-Version: 1.0
Content-Type: text/html; charset="utf-8"
Content-Transfer-Encoding: quoted-printable

<html><body><a href=3D"https://jobs.example.invalid/apply/5">Caf=C3=A9 Analyst Role</a></body></html>
"""

_EML_B64 = """From: alerts@b64.example.invalid
To: alex@example.invalid
Subject: Base64 alert
Date: Thu, 08 Jan 2026 12:00:00 +0000
MIME-Version: 1.0
Content-Type: text/html; charset="utf-8"
Content-Transfer-Encoding: base64

%s
"""

_EML_NONE = """From: news@newsletter.example.invalid
To: alex@example.invalid
Subject: Weekly digest
Date: Fri, 09 Jan 2026 13:00:00 +0000
MIME-Version: 1.0
Content-Type: text/html; charset="utf-8"

<html><body><a href="https://news.example.invalid/unsubscribe">Unsubscribe</a>
<a href="https://news.example.invalid/privacy">Privacy policy</a></body></html>
"""


def _write_demo_alerts(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "html_list.eml").write_text(_EML_HTML, encoding="utf-8")
    (folder / "plain.eml").write_text(_EML_PLAIN, encoding="utf-8")
    (folder / "qp.eml").write_text(_EML_QP, encoding="utf-8")
    b64_body = base64.b64encode(
        b'<html><body><a href="https://jobs.example.invalid/apply/6">Base64 Encoded Job</a></body></html>'
    ).decode("ascii")
    (folder / "b64.eml").write_text(_EML_B64 % b64_body, encoding="utf-8")
    (folder / "none.eml").write_text(_EML_NONE, encoding="utf-8")


def demo():
    print("=== PIECE 1.11 DEMO (parse_email_alerts.py) ===")
    tmp = Path(tempfile.mkdtemp(prefix="piece11_demo_"))
    alerts = tmp / "alerts"
    _write_demo_alerts(alerts)
    out = tmp / "email_alerts.sqlite"
    parse_folder(alerts, out)
    conn = sqlite3.connect(out)
    conn.row_factory = sqlite3.Row
    print("--- jobs ---")
    for r in conn.execute("SELECT job_id, title, company, location, posted_date, apply_url FROM jobs"):
        print(dict(r))
    print("--- email_files ---")
    for r in conn.execute("SELECT * FROM email_files"):
        print(dict(r))
    conn.close()


def selftest():
    tmp = Path(tempfile.mkdtemp(prefix="piece11_test_"))
    alerts = tmp / "alerts"
    _write_demo_alerts(alerts)
    out = tmp / "email_alerts.sqlite"
    n = parse_folder(alerts, out)
    assert n == 5, f"expected 5 jobs, got {n}"
    conn = sqlite3.connect(out)
    conn.row_factory = sqlite3.Row
    jobs = {r["apply_url"]: dict(r) for r in conn.execute("SELECT * FROM jobs")}
    # tracking link unwrapped by reading the url= parameter only (no visiting)
    j = jobs["https://jobs.example.invalid/apply/1"]
    assert j["title"] == "Graduate Analyst"
    assert j["company"] == "Barclays" and j["location"] == "London"
    assert j["posted_date"] == "2026-01-05"          # ISO date from the Date header
    assert j["source"] == "email" and j["description"] == UNKNOWN
    # "Title at Company, Location" pattern
    j2 = jobs["https://jobs.example.invalid/apply/2"]
    assert j2["company"] == "Acme Corp" and j2["location"] == "Manchester"
    # plain-text email: title line + url line
    assert jobs["https://jobs.example.invalid/apply/3"]["title"] == "Software Engineer Graduate"
    assert jobs["https://jobs.example.invalid/apply/4"]["title"] == "Data Analyst"
    # quoted-printable decoded
    assert jobs["https://jobs.example.invalid/apply/5"]["title"] == "Café Analyst Role"
    # base64 decoded
    assert jobs["https://jobs.example.invalid/apply/6"]["title"] == "Base64 Encoded Job"
    # unsubscribe-only email produced no jobs but is recorded
    files = {r["filename"]: r["jobs_found"] for r in conn.execute("SELECT filename, jobs_found FROM email_files")}
    assert files["none.eml"] == 0 and len(files) == 5
    # idempotent re-run: same job count
    n2 = parse_folder(alerts, out)
    count = conn.execute("SELECT COUNT(*) c FROM jobs").fetchone()["c"]
    assert n2 == 5 and count == 5, "re-run duplicated rows"
    # no network code in this file
    src = Path(__file__).read_text(encoding="utf-8")
    assert "urlopen" not in src and "requests." not in src, "this piece must not do network calls"
    conn.close()
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        parse_folder(Path(__file__).resolve().parent / "alerts",
                     Path(__file__).resolve().parent / "email_alerts.sqlite")
        print("Parsed alerts/ next to this file. Use --demo/--selftest for fake data.")
