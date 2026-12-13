# common.py - shared helpers for the site scrapers
import csv, html, re, sqlite3

UNK = "Unknown"

COLUMNS = ["job_id", "source", "title", "company", "location", "salary",
           "description", "posted_date", "closing_date", "job_url",
           "apply_url", "raw_record"]


def init_db(path):
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS jobs ("
        + ", ".join(f"{c} TEXT" for c in COLUMNS)
        + ", PRIMARY KEY (source, job_id))"
    )
    conn.commit()
    return conn


def save_job(conn, row):
    cols = ", ".join(COLUMNS)
    marks = ", ".join("?" for _ in COLUMNS)
    conn.execute(f"INSERT OR REPLACE INTO jobs ({cols}) VALUES ({marks})",
                 [row.get(c, "") for c in COLUMNS])
    conn.commit()


def is_known(conn, source, job_id):
    return conn.execute("SELECT 1 FROM jobs WHERE source=? AND job_id=?",
                        (source, job_id)).fetchone() is not None


def clean(text):
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>", "\n", text or "")
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    lines = (re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines())
    return "\n".join(ln for ln in lines if ln)


def money(lo, hi, symbol="£"):
    def fmt(v):
        return f"{symbol}{int(float(v)):,}"
    try:
        if lo not in ("", None) and hi not in ("", None) and float(lo) != float(hi):
            return f"{fmt(lo)} - {fmt(hi)}"
        v = lo if lo not in ("", None) else hi
        return fmt(v)
    except (TypeError, ValueError):
        return UNK


def export_csv(conn, source, path):
    cur = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM jobs WHERE source=?", (source,))
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        w.writerows(cur)
