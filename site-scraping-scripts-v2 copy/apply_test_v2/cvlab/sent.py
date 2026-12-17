"""What I sent: when a job is marked as sent, keep the exact files, the statements, the answers, the facts, the advert, the link and the date.
Later edits change nothing in a kept copy. Also: warn BEFORE applying twice to one employer or to a copy of a job already applied to."""
import hashlib
import json
import os
import shutil
import stat

from . import core, dupes, statements

STATUSES = ["applied", "interview", "offer", "rejected", "withdrawn"]


def _unique(dirpath, stem, ext):
    p = dirpath / f"{stem}{ext}"
    n = 2
    while p.exists():
        p = dirpath / f"{stem}-{n}{ext}"
        n += 1
    return p


def _sha_file(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def register_build(key, hash_, title="", company="", uploaded=False):
    c = core.connect()
    try:
        c.execute("INSERT INTO builds(key,hash,at,uploaded,title,company) VALUES(?,?,?,?,?,?) ON CONFLICT(key,hash) DO UPDATE SET at=excluded.at, "
                  "uploaded=MAX(uploaded, excluded.uploaded)", (key, hash_, core.now(), 1 if uploaded else 0, title, company))
        c.commit()
    finally:
        c.close()


def latest_build(key):
    c = core.connect()
    try:
        r = c.execute("SELECT hash FROM builds WHERE key=? ORDER BY uploaded DESC, at DESC LIMIT 1", (key,)).fetchone()
        return r[0] if r else None
    finally:
        c.close()


def warn_before(key, company, title=""):
    """Plain sentences, shown BEFORE a CV is made or a form is filled."""
    out = []
    c = core.connect()
    try:
        rows = [dict(r) for r in c.execute("SELECT id,key,company,title,sent_at,status FROM sent")]
    finally:
        c.close()
    copies = set(dupes.copies_of(key)) - {key}
    ck = core.company_key(company)
    for r in rows:
        if r["key"] == key:
            out.append(f"You already marked this job as sent on {r['sent_at'][:10]} (record #{r['id']}).")
        elif r["key"] in copies:
            out.append(f"This looks like a copy of a job you applied to on {r['sent_at'][:10]}: {r['title']} at {r['company']} (record #{r['id']}).")
        elif ck and core.company_key(r["company"]) == ck:
            out.append(f"You have already applied to {r['company']} on {r['sent_at'][:10]} for {r['title']} (record #{r['id']}). Check the employer allows a second application.")
    return out


def snapshot(key, *, title="", company="", link="", advert_text="", answers=None, letter_text="", field="", cv_hash=None):
    """Keep a permanent copy. Returns the new record id. Files are copied under unique names and made read-only."""
    from . import facts
    cv_hash = cv_hash or latest_build(key)
    out_dir = core.data_dir("sent")
    ts = core.now().replace(":", "").replace("-", "").replace("T", "-")
    stem = f"{ts}_{core.key_hash(key)}_{core.safe_name(key, 40)}"
    cv_file = docx_file = ""
    ids, layout = [], None
    if cv_hash:
        cache = core.data_dir("cache")
        for ext in ("pdf", "docx"):
            src = cache / f"{cv_hash}.{ext}"
            if src.exists():
                dst = _unique(out_dir, stem, "." + ext)
                shutil.copy2(src, dst)
                os.chmod(dst, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
                if ext == "pdf":
                    cv_file = str(dst)
                else:
                    docx_file = str(dst)
        meta = core.read_json(cache / f"{cv_hash}.json", {}) or {}
        layout = meta.get("layout")
    if layout:
        from .compose import used_statement_ids
        ids = used_statement_ids(layout)
    by_id = {d["id"]: d for d in statements.all_rows()}
    st = [{"id": i, "kind": by_id[i]["kind"], "section": by_id[i]["section"], "text": by_id[i]["text"], "meta": by_id[i]["meta"], "item_id": by_id[i]["item_id"],
           "tags": by_id[i]["tags"]} for i in ids if i in by_id]
    if layout:                                   # what was actually printed (short wordings included)
        printed = [layout.get("summary", "")] + [b for s in layout["sections"] for it in s["items"] for b in it["bullets"]] + [k["text"] for k in layout["skills"]]
    else:
        printed = []
    manifest = {"cv_sha256": _sha_file(__import__("pathlib").Path(cv_file)) if cv_file else "", "docx_sha256": _sha_file(__import__("pathlib").Path(docx_file)) if docx_file else "",
                "build_hash": cv_hash or "", "printed_lines": printed, "letter_sha256": hashlib.sha256((letter_text or "").encode()).hexdigest() if letter_text else ""}
    c = core.connect()
    try:
        cur = c.execute("INSERT INTO sent(key,company,title,sent_at,link,field,cv_file,docx_file,letter_text,answers_json,facts_json,statement_ids,statements_json,advert_text,"
                        "status,manifest) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'applied', ?)",
                        (key, company, title, core.now(), link, field, cv_file, docx_file, letter_text or "", json.dumps(answers or [], ensure_ascii=False),
                         json.dumps(facts.load(), ensure_ascii=False), json.dumps(ids), json.dumps(st, ensure_ascii=False), advert_text or "", json.dumps(manifest, ensure_ascii=False)))
        sid = cur.lastrowid
        c.execute("INSERT INTO sent_events(sent_id, at, status, note) VALUES(?,?,?,?)", (sid, core.now(), "applied", "marked as sent"))
        core.log(c, f"sent snapshot {sid} for {key}")
        c.commit()
        return sid
    finally:
        c.close()


def get(sid):
    c = core.connect()
    try:
        r = c.execute("SELECT * FROM sent WHERE id=?", (sid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        for k in ("answers_json", "facts_json", "statement_ids", "statements_json", "manifest"):
            try:
                d[k] = json.loads(d[k] or "null")
            except ValueError:
                d[k] = None
        d["events"] = [dict(e) for e in c.execute("SELECT at,status,note FROM sent_events WHERE sent_id=? ORDER BY id", (sid,))]
        return d
    finally:
        c.close()


def all_sent():
    c = core.connect()
    try:
        return [dict(r) for r in c.execute("SELECT id,key,company,title,sent_at,status,next_action,next_action_date,field FROM sent ORDER BY sent_at DESC, id DESC")]
    finally:
        c.close()


def for_company(company):
    ck = core.company_key(company)
    return [r for r in all_sent() if ck and core.company_key(r["company"]) == ck]


def update(sid, status=None, notes=None, next_action=None, next_action_date=None):
    """Only the status, notes and next action can change. The files, statements, answers and advert never do."""
    c = core.connect()
    try:
        r = c.execute("SELECT status FROM sent WHERE id=?", (sid,)).fetchone()
        if not r:
            raise KeyError(sid)
        if status and status not in STATUSES:
            raise ValueError("unknown status")
        if next_action_date:
            from .deadlines import parse_date
            next_action_date = parse_date(next_action_date)
            if not next_action_date:
                raise ValueError("Write the date like 2026-12-31.")
        if status and status != r["status"]:
            c.execute("UPDATE sent SET status=? WHERE id=?", (status, sid))
            c.execute("INSERT INTO sent_events(sent_id, at, status, note) VALUES(?,?,?,?)", (sid, core.now(), status, (notes or "")[:200]))
        if notes is not None:
            c.execute("UPDATE sent SET notes=? WHERE id=?", (notes, sid))
        if next_action is not None:
            c.execute("UPDATE sent SET next_action=? WHERE id=?", (next_action, sid))
        if next_action_date is not None:
            c.execute("UPDATE sent SET next_action_date=? WHERE id=?", (next_action_date or "", sid))
        c.commit()
    finally:
        c.close()


def claims(sid):
    """The statements this application made, grouped by job or course: the interview preparation list."""
    d = get(sid)
    if not d:
        return []
    sts = d["statements_json"] or []
    items = {s["id"]: s for s in sts if s["kind"] == "item"}
    out = []
    if any(s["kind"] == "summary" for s in sts):
        out.append(("Summary", [s["text"] for s in sts if s["kind"] == "summary"]))
    for iid, it in items.items():
        m = it["meta"]
        out.append((" - ".join(x for x in (m.get("org"), m.get("role"), m.get("dates")) if x), [s["text"] for s in sts if s["kind"] == "bullet" and s["item_id"] == iid]))
    if any(s["kind"] == "skill" for s in sts):
        out.append(("Skills", [s["text"] for s in sts if s["kind"] == "skill"]))
    return out


def verify(sid):
    """Are the kept files still exactly what was sent? -> list of problems (empty = fine)."""
    d = get(sid)
    out = []
    if not d:
        return ["no such record"]
    from pathlib import Path
    for f, h in ((d["cv_file"], d["manifest"].get("cv_sha256")), (d["docx_file"], d["manifest"].get("docx_sha256"))):
        if f and (not Path(f).exists() or _sha_file(Path(f)) != h):
            out.append(f"{Path(f).name} is missing or has changed")
    return out
