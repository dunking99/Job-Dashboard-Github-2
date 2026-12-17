"""Shortlist store: jobs Alex has saved, kept in shortlist.sqlite (next to this file).

No Streamlit in here, so any page can use it:
    import shortlist as sl
    sl.add(site, job_id, title=..., company=..., location=..., job_url=..., closing_date=...)
    sl.remove(site, job_id);  sl.is_saved(site, job_id);  sl.saved_keys();  sl.list_jobs();  sl.set_note(site, job_id, "...")
    path = sl.export_xlsx()          # .xlsx if openpyxl is installed, otherwise a .csv (utf-8-sig, opens in Excel)

Key = (site, job_id), the same as jobs_browse.sqlite and lifecycle.sqlite.  Title/company/location/link are copied in
when a job is saved, so the list survives rebuilding the browse database.  Status (open/closed...) is read live from
lifecycle.sqlite when it exists; nothing is stored about it here.
    python shortlist.py selftest"""
import csv
import os
import sqlite3
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "shortlist.sqlite")
LIFECYCLE = os.path.join(HERE, "lifecycle.sqlite")
FIELDS = ("title", "company", "location", "salary", "closing_date", "job_url", "sector")
COLS = ("site", "job_id") + FIELDS + ("saved_at", "note")


def _conn(db=None):
    c = sqlite3.connect(db or DB)
    c.execute("""CREATE TABLE IF NOT EXISTS shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, company TEXT,
        location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, note TEXT DEFAULT '',
        PRIMARY KEY(site, job_id))""")
    return c


def add(site, job_id, db=None, **info):
    """Save a job (again = refresh the copied details; saved_at and note are kept)."""
    vals = [None if info.get(f) is None else str(info.get(f)) for f in FIELDS]
    with _conn(db) as c:
        c.execute(f"""INSERT INTO shortlist(site, job_id, {', '.join(FIELDS)}, saved_at, note) VALUES (?,?,{','.join('?' * len(FIELDS))},?, '')
            ON CONFLICT(site, job_id) DO UPDATE SET {', '.join(f'{f}=excluded.{f}' for f in FIELDS)}""",
                  [site, str(job_id)] + vals + [datetime.now().strftime("%Y-%m-%d %H:%M")])
    c.close()


def remove(site, job_id, db=None):
    with _conn(db) as c:
        n = c.execute("DELETE FROM shortlist WHERE site=? AND job_id=?", (site, str(job_id))).rowcount
    c.close()
    return n > 0


def set_note(site, job_id, note, db=None):
    with _conn(db) as c:
        c.execute("UPDATE shortlist SET note=? WHERE site=? AND job_id=?", (note or "", site, str(job_id)))
    c.close()


def is_saved(site, job_id, db=None):
    c = _conn(db)
    hit = c.execute("SELECT 1 FROM shortlist WHERE site=? AND job_id=?", (site, str(job_id))).fetchone()
    c.close()
    return hit is not None


def saved_keys(db=None):
    """{(site, job_id)} of every saved job (one query, for ticking boxes in a table)."""
    c = _conn(db)
    keys = {(s, j) for s, j in c.execute("SELECT site, job_id FROM shortlist")}
    c.close()
    return keys


def _status(keys, lifecycle=None):
    path = lifecycle or LIFECYCLE
    if not os.path.exists(path):
        return {}
    try:
        lc = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        out = {}
        for site, job_id in keys:
            r = lc.execute("SELECT status, reason FROM status WHERE site=? AND job_id=?", (site, job_id)).fetchone()
            if r:
                out[(site, job_id)] = r
        lc.close()
        return out
    except sqlite3.Error:
        return {}


def list_jobs(db=None, lifecycle=None):
    """Saved jobs, newest first, as dicts with the stored columns plus status / status_reason from lifecycle.sqlite
    ('not tracked' if the tracker has no row for it)."""
    c = _conn(db)
    rows = [dict(zip(COLS, r)) for r in c.execute(f"SELECT {', '.join(COLS)} FROM shortlist ORDER BY saved_at DESC, rowid DESC")]
    c.close()
    st = _status([(r["site"], r["job_id"]) for r in rows], lifecycle)
    for r in rows:
        r["status"], r["status_reason"] = st.get((r["site"], r["job_id"]), ("not tracked", ""))
    return rows


HEAD = [("site", "Site"), ("company", "Company"), ("title", "Title"), ("location", "Location"), ("salary", "Salary"),
        ("closing_date", "Closing Date"), ("status", "Status"), ("status_reason", "Status Reason"), ("sector", "Sector"),
        ("note", "Note"), ("saved_at", "Saved At"), ("job_url", "Link"), ("job_id", "Job ID")]


def export_xlsx(path=None, db=None, lifecycle=None):
    """Write the shortlist to Excel. Returns the file written: .xlsx with openpyxl, else .csv (utf-8-sig)."""
    rows = list_jobs(db, lifecycle)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    base = os.path.splitext(path)[0] if path else os.path.join(HERE, f"shortlist_{stamp}")
    try:
        import openpyxl
        from openpyxl.styles import Font
    except ImportError:
        openpyxl = None
    if openpyxl:
        out = base + ".xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Shortlist"
        ws.append([h for _, h in HEAD])
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for r in rows:
            ws.append([r.get(k) or "" for k, _ in HEAD])
        ws.freeze_panes = "A2"
        wb.save(out)
    else:
        out = base + ".csv"
        with open(out, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow([h for _, h in HEAD])
            for r in rows:
                w.writerow([r.get(k) or "" for k, _ in HEAD])
    return out


def to_bytes(db=None, lifecycle=None):
    """(bytes, file name, mime) of the export, for a download button. Uses a temp file, then deletes it."""
    import tempfile
    d = tempfile.mkdtemp(prefix="shortlist_")
    out = export_xlsx(os.path.join(d, "shortlist"), db, lifecycle)
    with open(out, "rb") as f:
        data = f.read()
    os.remove(out)
    os.rmdir(d)
    name = f"shortlist_{datetime.now().strftime('%Y-%m-%d')}{os.path.splitext(out)[1]}"
    mime = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if out.endswith(".xlsx") else "text/csv")
    return data, name, mime


def selftest():
    import tempfile
    d = tempfile.mkdtemp(prefix="shortlist_test_")
    db, lc = os.path.join(d, "s.sqlite"), os.path.join(d, "l.sqlite")
    l = sqlite3.connect(lc)
    l.execute("CREATE TABLE status(site TEXT, job_id TEXT, status TEXT, reason TEXT)")
    l.execute("INSERT INTO status VALUES ('Prospects', '7', 'closed', 'closing date passed')")
    l.commit()
    l.close()
    add("Prospects", 7, db=db, title="Analyst", company="Acme", job_url="https://example.org/7")
    add("Reed", "a1", db=db, title="Graduate", company="B & Co", location="London")
    assert is_saved("Prospects", "7", db) and is_saved("Reed", "a1", db) and not is_saved("Reed", "zz", db)
    assert saved_keys(db) == {("Prospects", "7"), ("Reed", "a1")}
    set_note("Reed", "a1", "apply by Friday", db)
    add("Reed", "a1", db=db, title="Graduate Analyst", company="B & Co")      # re-save keeps the note
    rows = {r["job_id"]: r for r in list_jobs(db, lc)}
    assert rows["a1"]["note"] == "apply by Friday" and rows["a1"]["title"] == "Graduate Analyst"
    assert rows["7"]["status"] == "closed" and rows["a1"]["status"] == "not tracked"
    out = export_xlsx(os.path.join(d, "x"), db, lc)
    assert os.path.exists(out) and os.path.getsize(out) > 0
    if out.endswith(".csv"):
        with open(out, encoding="utf-8-sig") as f:
            txt = f.read()
        assert "apply by Friday" in txt and txt.startswith("Site,Company,Title")
    data, name, mime = to_bytes(db, lc)
    assert data and name.startswith("shortlist_")
    assert remove("Reed", "a1", db) and not remove("Reed", "a1", db) and saved_keys(db) == {("Prospects", "7")}
    print(f"SELFTEST PASSED (export written as {os.path.splitext(out)[1]})")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        selftest()
    else:
        print(__doc__)
