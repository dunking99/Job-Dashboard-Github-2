"""Local receiver for UniHub (Bath MyFuture) jobs.

UniHub needs the student's login, so the fetching runs inside the user's own
logged-in browser tab. That page script POSTs each job here, and this script saves it
into the shared jobs table with source='unihub'. No cookies or passwords ever reach
this script. Listens on 127.0.0.1 only.

Run:  python3 receiver.py   (Ctrl+C to stop)
"""
import csv
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import clean, init_db, save_job  # noqa: E402

SOURCE = "unihub"
BASE = "https://unihub.bath.ac.uk/s/myfuture/jobs/"
PORT = 61641
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unihub_jobs.sqlite")
conn = init_db(DB_FILE)  # UniHub has its own database, separate from the shared one
saved = 0


CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unihub_jobs.csv")
CSV_COLUMNS = ["Job ID", "Title", "Company", "Location", "Salary", "Posted Date", "Closing Date", "Link"]


def uk_date(iso):
    # YYYY-MM-DD, not DD/MM/YYYY: spreadsheets sort DD/MM text by the day first, which breaks
    # chronological order. ISO dates sort correctly even as text and are read as real dates.
    return iso[:10] if iso and len(iso) >= 10 else ""


def export_csv(c=None):
    """Rewrite the human-readable CSV (same layout as w4mp_jobs.csv) from the database."""
    rows = (c or conn).execute(
        "SELECT job_id, title, company, location, salary, posted_date, closing_date, job_url "
        "FROM jobs WHERE source = ? ORDER BY posted_date DESC, CAST(job_id AS INTEGER) DESC",
        (SOURCE,),
    ).fetchall()
    tmp = CSV_FILE + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:  # BOM so Excel reads £ correctly
        w = csv.writer(f)
        w.writerow(CSV_COLUMNS)
        for jid, title, company, loc, salary, posted, closing, url in rows:
            w.writerow([jid, title or "", company or "", loc or "", salary or "", uk_date(posted), uk_date(closing), url or ""])
    os.replace(tmp, CSV_FILE)  # atomic: never leaves a half-written file
    return len(rows)


def to_text(v):
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        return "; ".join(filter(None, (to_text(x) for x in v))) or None
    if isinstance(v, dict):
        return ", ".join(str(x) for x in v.values() if x) or None
    return str(v)


def date_only(v):
    return v[:10] if isinstance(v, str) and v else None


def build(item, detail):
    job = dict((detail or {}).get("job") or {})
    org = (detail or {}).get("organisation") or {}
    # never store the user's own details that the API echoes back
    raw = {"list": item, "detail": {k: v for k, v in (detail or {}).items() if k != "jobSeekerEmail"}}
    jid = str(item["id"])
    dh = job.get("detailsHtml") or ""
    if job.get("detailsIsHtml", True):
        dh = re.sub(r"(?i)<br\s*/?>|</(p|div|h[1-6]|li|ul|ol)>", "\n", dh)  # keep line breaks
        desc = re.sub(r"\n{3,}", "\n\n", clean(dh))
    else:
        desc = dh
    return {
        "job_id": jid,
        "source": SOURCE,
        "title": item.get("name") or job.get("name"),
        "company": item.get("employerName") or (detail or {}).get("employerName"),
        "location": item.get("location") or to_text(job.get("locations")),
        "salary": to_text(job.get("remuneration")),
        "description": desc or to_text(job.get("summary")),
        "posted_date": date_only(item.get("published") or job.get("publish")),
        "closing_date": date_only(job.get("expire")),
        "job_url": BASE + jid,
        "apply_url": job.get("applicationUrl") or org.get("website"),
        "raw_record": json.dumps(raw, ensure_ascii=False),
    }


class H(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "https://unihub.bath.ac.uk")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        global saved
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            save_job(conn, build(body["item"], body.get("detail")))
            saved += 1
            export_csv()
            code, msg = 200, b"ok"
        except Exception as e:  # report, don't crash the run
            print("save failed:", repr(e))
            code, msg = 500, str(e).encode()
        self.send_response(code)
        self._cors()
        self.end_headers()
        self.wfile.write(msg)
        if saved % 20 == 0:
            print("saved so far:", saved)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"UniHub receiver on http://127.0.0.1:{PORT}  (Ctrl+C to stop)\nSaving to {DB_FILE}\nCSV: {CSV_FILE} ({export_csv()} rows)")
    import os as _os, sys as _sys; _sys.path.append(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../apply")); from cvlab import security as _lab_security; _lab_security.install(H)   # Host and Origin checks
    HTTPServer(("127.0.0.1", PORT), H).serve_forever()
