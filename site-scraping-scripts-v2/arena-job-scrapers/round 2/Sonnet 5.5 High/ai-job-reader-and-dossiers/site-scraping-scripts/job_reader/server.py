"""AI Job Reader  -  http://127.0.0.1:8640

An AI reads adverts so you do not have to. Run:  python server.py
Test:  python server.py --selftest   (add --root PATH to use a fake project made by make_fake_data.py)
Standard library only. Your job databases are only ever opened read-only.
"""
import argparse
import hashlib
import json
import os
import sys
import threading
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import jobcore as jc  # noqa: E402
import reader_logic as rl  # noqa: E402
from jobcore import HttpError  # noqa: E402

KEY, PORT = "job_reader", 8640
STATIC = os.path.join(HERE, "static")
PAGES = ("/", "/job")
_AI = {"mod": None}
BATCH = {"running": False, "stop": False, "total": 0, "done": 0, "failed": 0, "message": "", "current": "",
         "log": [], "used_start": 0, "requests": 0}
LOCK = threading.Lock()
WAIT = {"n": None, "at": 0.0, "busy": False}


# ------------------------------------------------------------------ storage
def dbpath():
    return os.path.join(jc.data_dir(), "reader.sqlite")


def sql(q, args=()):
    return jc.dbx(dbpath(), rl.RESULTS_SCHEMA, q, args)


def ai():
    if _AI["mod"] is None:
        _AI["mod"] = jc.load_ai()
    return _AI["mod"]


def ai_status():
    a = ai()
    if a is None:
        return {"ready": False, "reason": "the AI helper (ai/ai_client.py) was not found", "model": "", "used_today": 0, "daily_limit": 0}
    try:
        return a.status()
    except Exception as e:
        return {"ready": False, "reason": f"AI status unavailable: {e}", "model": "", "used_today": 0, "daily_limit": 0}


def get_profile():
    r = sql("SELECT text FROM profile WHERE id=1")
    return r[0]["text"] if r else ""


def phash(t):
    return hashlib.sha256(t.strip().encode("utf-8")).hexdigest()[:16]


def load_result(site, job_id):
    r = sql("SELECT data, read_at, model, cut_note FROM results WHERE site=? AND job_id=?", (site, job_id))
    if not r:
        return None
    d = json.loads(r[0]["data"] or "{}")
    d["read_at"], d["model"] = r[0]["read_at"], r[0]["model"]
    return d


def save_result(site, job, data):
    c = rl.index_columns(data)
    a = ai()
    try:
        model = a.settings()["AI_MODEL"] if a else ""
    except Exception:
        model = ""
    ph = (data["parts"].get("fit") or {}).get("profile_hash", "")
    sql("INSERT OR REPLACE INTO results(site, job_id, title, company, ckey, fingerprint, read_at, model, data, cut_note, "
        "profile_hash, parts, level, years, sal_min, sal_max, work_mode, contract, sponsor, closing, warn_n, fit, degree) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (site, job["job_id"], job["title"], job["company"], jc.key(job["company"]), data["fingerprint"],
         data.get("read_at") or jc.now_iso(), model, json.dumps(data, ensure_ascii=False), data.get("cut", ""), ph,
         ",".join(data["parts"]), c["level"], c["years"], c["sal_min"], c["sal_max"], c["work_mode"], c["contract"],
         c["sponsor"], c["closing"], c["warn_n"], c["fit"], c["degree"]))


def fmt_salary(v):
    if not v:
        return ""
    lo, hi, per = v.get("min"), v.get("max"), v.get("period")
    a = f"\u00a3{lo:,.0f}" if lo is not None else ""
    b = f"\u00a3{hi:,.0f}" if hi is not None else ""
    s = a if (a == b or not b) else (b if not a else f"{a}\u2013{b}")
    return s + (f" per {per}" if per else "")


# ----------------------------------------------------- choosing the adverts
def candidates():
    """Saved jobs, then tracked jobs, then open non-duplicate Strong jobs. Each is (site key, job id, group)."""
    out, seen = [], set()

    def add(site, jid, group):
        if site and jid and (site, jid) not in seen:
            seen.add((site, jid))
            out.append({"site": site, "job_id": jid, "group": group})
    l2k = {s["label"]: k for k, s in jc.sources().items()}
    con = jc.tool("shortlist")
    if con:
        try:
            for r in jc.srows(con, "SELECT site, job_id FROM shortlist ORDER BY saved_at DESC"):
                add(l2k.get(r["site"], r["site"]), r["job_id"], "saved")
        finally:
            con.close()
    con = jc.tool("desk")
    if con:
        try:
            for r in jc.srows(con, "SELECT key, status, notes FROM track ORDER BY updated_at DESC"):
                st = (r["status"] or "").strip()
                if st == "skip" or not (st or (r["notes"] or "").strip()):
                    continue
                site, _, jid = (r["key"] or "").partition(":")
                add(site, jid, "tracked")
        finally:
            con.close()
    con = jc.tool("scores")
    if con:
        try:
            for r in jc.srows(con, "SELECT site, job_id FROM scores WHERE band='Strong' AND COALESCE(dup,0)=0 "
                                   "ORDER BY score DESC, site, job_id"):
                add(r["site"], r["job_id"], "strong")
        finally:
            con.close()
    return out


def plan(size, want_fit):
    cands = candidates()
    prof = get_profile().strip()
    want_fit = bool(want_fit and prof)
    ph = phash(prof) if want_fit else ""
    have = {(r["site"], r["job_id"]): r for r in sql("SELECT site, job_id, fingerprint, parts, profile_hash FROM results")}
    stats, items, scanned, srcs, finished = Counter(), [], 0, jc.sources(), False
    for chunk in jc.chunks(cands, 150):
        by_site = {}
        for c in chunk:
            by_site.setdefault(c["site"], []).append(c["job_id"])
        jobs, life = {}, {}
        for site, ids in by_site.items():
            if site in srcs and srcs[site]["exists"]:
                for jid, j in jc.fetch_jobs(site, ids, desc=True).items():
                    jobs[(site, jid)] = j
                for jid, lc in jc.lifecycle_map(site, ids).items():
                    life[(site, jid)] = lc
        for c in chunk:
            scanned += 1
            k = (c["site"], c["job_id"])
            j = jobs.get(k)
            if j is None:
                db_ok = c["site"] in srcs and srcs[c["site"]]["exists"]
                stats["not_found" if db_ok else "database_missing"] += 1
                continue
            text = jc.plain(j.get("description"))
            if len(text) < rl.MIN_DESC:
                stats["no_description"] += 1
                continue
            if c["group"] == "strong" and (j["closed"] or (life.get(k) or {}).get("status") == "closed"):
                stats["closed"] += 1
                continue
            fp = rl.fingerprint(j, text)
            row, stub = have.get(k), None
            if row:
                stub = {"fingerprint": row["fingerprint"],
                        "parts": {p: ({"profile_hash": row["profile_hash"]} if p == "fit" else {})
                                  for p in (row["parts"] or "").split(",") if p}}
            need = rl.needed_parts(stub, fp, want_fit, ph)
            if not need:
                stats["already_read"] += 1
                continue
            items.append({"site": c["site"], "site_label": j["source"], "job_id": c["job_id"], "title": j["title"],
                          "company": j["company"], "group": c["group"], "parts": need, "requests": len(need),
                          "cut": rl.prepare_text(text)[1]})
            if len(items) >= size:
                finished = True
                break
        if finished:
            break
    st = ai_status()
    return {"items": items, "adverts": len(items), "requests": sum(i["requests"] for i in items), "stats": dict(stats),
            "scanned": scanned, "candidates": len(cands), "want_fit": want_fit, "profile_set": bool(prof),
            "left_today": max(0, st.get("daily_limit", 0) - st.get("used_today", 0)), "ai": st}


def process(site, job_id, want_fit):
    """Read one advert (only the parts still missing) and save it. Raises AI errors."""
    a = ai()
    if a is None:
        raise HttpError(503, "The AI helper (ai/ai_client.py) was not found")
    job = jc.fetch_jobs(site, [job_id], desc=True).get(job_id)
    if not job:
        raise HttpError(404, "Advert not found (its database is missing or the advert was removed)")
    text = jc.plain(job["description"])
    if len(text) < rl.MIN_DESC:
        raise HttpError(422, "This advert has no description to read")
    prof = get_profile().strip()
    want_fit = bool(want_fit and prof)
    ph = phash(prof)
    fp = rl.fingerprint(job, text)
    old = load_result(site, job_id)
    data = old if old and old.get("fingerprint") == fp else {"fingerprint": fp, "parts": {}, "errors": {}}
    data["rules"] = rl.quick_flags(job, text)
    try:
        rl.read_advert(a, job, text, data, want_fit, prof, ph)
    finally:
        if data["parts"]:
            save_result(site, job, data)
    if data["errors"] and not data["parts"]:
        raise HttpError(502, "The AI's replies could not be used: " + "; ".join(data["errors"].values()))
    return data


def ai_errors(fn):
    a = ai()
    try:
        return fn()
    except a.AILimit as e:
        raise HttpError(429, str(e)) from None
    except a.AIOff as e:
        raise HttpError(503, str(e)) from None
    except a.AIError as e:
        raise HttpError(502, str(e)) from None


# --------------------------------------------------------------------- batch
def start_batch(size, want_fit):
    st = ai_status()
    if not st.get("ready"):
        raise HttpError(409, "AI is not available: " + (st.get("reason") or "unknown"))
    with LOCK:
        if BATCH["running"]:
            raise HttpError(409, "A batch is already running")
        pl = plan(size, want_fit)
        if not pl["items"]:
            raise HttpError(400, "Nothing to read: everything chosen is already read or has no description")
        BATCH.update(running=True, stop=False, total=len(pl["items"]), done=0, failed=0, message="Reading...",
                     current="", log=[], used_start=st["used_today"], requests=0)
    threading.Thread(target=run_batch, args=(pl["items"], pl["want_fit"]), daemon=True).start()
    return {"started": True, "total": len(pl["items"])}


def run_batch(items, want_fit):
    a = ai()
    try:
        for it in items:
            if BATCH["stop"]:
                BATCH["message"] = "Stopped. Adverts already read are saved; press Start again to carry on."
                break
            BATCH["current"] = f"{it['title']} \u2014 {it['company']}"
            try:
                process(it["site"], it["job_id"], want_fit)
                BATCH["done"] += 1
            except (a.AIOff, a.AILimit) as e:
                BATCH["message"] = f"Stopped: {e}. Adverts already read are saved."
                BATCH["log"].append(str(e))
                break
            except Exception as e:
                BATCH["failed"] += 1
                BATCH["log"].append(f"{it['title']}: {getattr(e, 'message', e)}")
            try:
                BATCH["requests"] = a.used_today() - BATCH["used_start"]
            except Exception:
                pass
        else:
            BATCH["message"] = "Finished."
    finally:
        BATCH["running"] = False
        BATCH["current"] = ""
        WAIT["at"] = 0.0


def refresh_waiting():
    if WAIT["busy"]:
        return
    WAIT["busy"] = True

    def work():
        try:
            con = jc.tool("scores")
            if con is None:
                WAIT["n"] = None
            else:
                try:
                    strong = {(r["site"], r["job_id"]) for r in jc.srows(
                        con, "SELECT site, job_id FROM scores WHERE band='Strong' AND COALESCE(dup,0)=0")}
                finally:
                    con.close()
                done = {(r["site"], r["job_id"]) for r in sql("SELECT site, job_id FROM results WHERE parts LIKE '%facts%'")}
                WAIT["n"] = len(strong - done)
            WAIT["at"] = time.time()
        except Exception:
            pass
        finally:
            WAIT["busy"] = False
    threading.Thread(target=work, daemon=True).start()


# ----------------------------------------------------------------- API: info
def summary_cards():
    r = sql("SELECT COUNT(*) n, SUM(warn_n>0) w, SUM(fit IN ('strong','good')) g FROM results")[0]
    if time.time() - WAIT["at"] > 600:
        refresh_waiting()
    n, w, g = r["n"] or 0, r["w"] or 0, r["g"] or 0
    waiting = "..." if WAIT["n"] is None else f"{WAIT['n']:,}"
    return [
        {"title": "Adverts read", "value": f"{n:,}", "detail": "read by the AI Job Reader", "path": "/?tab=browse"},
        {"title": "Waiting to read", "value": waiting, "detail": "Strong adverts not read yet (approx.)", "path": "/"},
        {"title": "Good fits found", "value": f"{g:,}", "detail": "judged strong or good for what you want", "path": "/?tab=browse&fit=strong,good"},
        {"title": "Warning signs", "value": f"{w:,}", "detail": "adverts with a warning sign", "path": "/?tab=browse&warn=any"},
    ]


def api_status(req):
    return {"ai": ai_status(),
            "sources": [{"key": k, "label": s["label"], "found": s["exists"]} for k, s in jc.sources().items()],
            "read": sql("SELECT COUNT(*) n FROM results")[0]["n"], "profile_set": bool(get_profile().strip()),
            "scored_at": jc.scored_at(), "dossiers_port": jc.peer_port("dossiers", 8630),
            "tools": {k: os.path.isfile(jc.spath(*v)) for k, v in jc.TOOLS.items() if k != "ch"}, "batch": dict(BATCH)}


def api_profile_get(req):
    return {"text": get_profile()}


def api_profile_set(req):
    text = str(req.body.get("text") or "")[:3000]
    sql("INSERT OR REPLACE INTO profile(id, text, updated_at) VALUES (1, ?, ?)", (text, jc.now_iso()))
    return {"ok": True, "saved": len(text)}


def api_plan(req):
    try:
        size = max(1, min(500, int(req.arg("size", "10"))))
    except ValueError:
        size = 10
    return plan(size, req.arg("fit") == "1")


def api_batch_start(req):
    try:
        size = max(1, min(500, int(req.body.get("size", 10))))
    except (TypeError, ValueError):
        size = 10
    return start_batch(size, bool(req.body.get("fit")))


def api_batch_stop(req):
    BATCH["stop"] = True
    return {"ok": True}


def api_batch_status(req):
    return dict(BATCH)


# ------------------------------------------------------------- API: one job
def dossier_info(company):
    ek = jc.key(company)
    out = {"port": jc.peer_port("dossiers", 8630), "name": company, "has_notes": False, "pinned": False, "company": ""}
    con = jc.try_ro(jc.spath("dossiers", "dossiers.sqlite"))
    if con is None:
        return out
    try:
        r = jc.srows(con, "SELECT notes, questions, pinned FROM notes WHERE ekey=?", (ek,))
        if r:
            out["has_notes"] = bool((r[0]["notes"] or "").strip() or (r[0]["questions"] or "").strip())
            out["pinned"] = bool(r[0]["pinned"])
        c = jc.srows(con, "SELECT choice, snapshot FROM choice WHERE ekey=?", (ek,))
        if c:
            try:
                out["company"] = json.loads(c[0]["snapshot"] or "{}").get("name", "") if c[0]["choice"] == "number" else "none chosen"
            except ValueError:
                pass
    finally:
        con.close()
    return out


def job_payload(site, job_id):
    j = jc.fetch_jobs(site, [job_id], desc=True).get(job_id)
    if j is None:
        raise HttpError(404, "Advert not found. Its database may be missing, or the advert was removed.")
    text = jc.plain(j.pop("description", ""))
    sc = jc.score_map(site, [job_id]).get(job_id)
    if sc:
        sc = dict(sc)
        sc["reasons"] = jc.decode_reasons(sc.get("reasons"), jc.reason_texts())
        sc["scored_at"] = jc.scored_at()
    lc = jc.lifecycle_map(site, [job_id]).get(job_id)
    if lc and lc.get("status") == "closed":
        j["closed"], j["closed_why"] = True, "your lifecycle tracker marks it closed"
    sl = jc.shortlist_map().get((site, job_id))
    tr = jc.track_map().get((site, job_id))
    res = load_result(site, job_id)
    stale = bool(res and len(text) >= rl.MIN_DESC and res.get("fingerprint") != rl.fingerprint(j, text))
    j["job_url"], j["apply_url"] = jc.safe_url(j["job_url"]), jc.safe_url(j["apply_url"])
    return {"job": j, "text": text[:40000], "text_cut": len(text) > 40000, "can_read": len(text) >= rl.MIN_DESC,
            "score": sc, "lifecycle": lc, "saved": sl, "track": tr, "events": jc.events_for(site, job_id),
            "result": res, "stale": stale, "rules": rl.quick_flags(j, text), "dossier": dossier_info(j["company"]),
            "ai": ai_status(), "profile_set": bool(get_profile().strip())}


def api_job(req):
    site, jid = req.arg("site"), req.arg("job_id")
    if not site or not jid:
        raise HttpError(400, "site and job_id are needed")
    return job_payload(site, jid)


def api_read(req):
    site, jid = str(req.body.get("site") or ""), str(req.body.get("job_id") or "")
    if not site or not jid:
        raise HttpError(400, "site and job_id are needed")
    st = ai_status()
    if not st.get("ready"):
        raise HttpError(409, "AI is not available: " + (st.get("reason") or "unknown"))
    ai_errors(lambda: process(site, jid, bool(req.body.get("fit"))))
    return job_payload(site, jid)


# --------------------------------------------------------- API: browse/check
def brief(r):
    d = json.loads(r["data"] or "{}")
    parts = d.get("parts") or {}
    sal = (parts.get("facts") or {}).get("salary") or {}
    return {"site": r["site"], "site_label": jc.label_of(r["site"]), "job_id": r["job_id"], "title": r["title"],
            "company": r["company"], "level": r["level"], "years": r["years"], "work_mode": r["work_mode"],
            "contract": r["contract"], "sponsor": r["sponsor"], "closing": r["closing"], "warn_n": r["warn_n"],
            "fit": r["fit"], "degree": r["degree"], "read_at": r["read_at"],
            "salary": fmt_salary(sal.get("value")) if sal.get("status") == "confirmed" else "",
            "summary": (parts.get("review") or {}).get("summary") or ""}


SORTS = {"recent": "read_at DESC",
         "fit": "CASE fit WHEN 'strong' THEN 0 WHEN 'good' THEN 1 WHEN 'partial' THEN 2 WHEN 'poor' THEN 3 ELSE 4 END, read_at DESC",
         "salary": "COALESCE(sal_max, sal_min) IS NULL, COALESCE(sal_max, sal_min) DESC",
         "closing": "closing IS NULL, closing ASC", "years": "years IS NULL, years ASC",
         "title": "title COLLATE NOCASE", "warnings": "warn_n DESC, read_at DESC"}


def api_results(req):
    q, where, args = req.q, ["1=1"], []

    def multi(col, name):
        vals = [v for v in q.get(name, "").split(",") if v]
        if vals:
            real = [v for v in vals if v != "_none"]
            cond = f"{col} IN ({jc.qs(real)})" if real else "0"
            if "_none" in vals:
                cond = f"({cond} OR {col} IS NULL)"
            where.append(cond)
            args.extend(real)
    for col, name in (("level", "level"), ("work_mode", "mode"), ("sponsor", "sponsor"), ("contract", "contract"),
                      ("fit", "fit"), ("degree", "degree"), ("site", "site")):
        multi(col, name)
    if q.get("warn") == "any":
        where.append("warn_n > 0")
    elif q.get("warn") == "none":
        where.append("warn_n = 0")
    for name, cond, cast in (("years_max", "years IS NOT NULL AND years <= ?", int),
                             ("sal_min", "COALESCE(sal_max, sal_min) >= ?", float)):
        if q.get(name):
            try:
                args.append(cast(q[name]))
                where.append(cond)
            except ValueError:
                pass
    if q.get("q"):
        like = "%" + q["q"].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(title LIKE ? ESCAPE '\\' OR company LIKE ? ESCAPE '\\')")
        args += [like, like]
    if q.get("closing_before"):
        where.append("closing IS NOT NULL AND closing <= ?")
        args.append(q["closing_before"])
    w = " AND ".join(where)
    order = SORTS.get(q.get("sort"), SORTS["recent"])
    try:
        offset = max(0, int(q.get("offset", "0")))
    except ValueError:
        offset = 0
    total = sql(f"SELECT COUNT(*) n FROM results WHERE {w}", args)[0]["n"]
    got = sql(f"SELECT * FROM results WHERE {w} ORDER BY {order} LIMIT 50 OFFSET ?", args + [offset])
    return {"total": total, "offset": offset, "rows": [brief(r) for r in got]}


def field_status(res, field):
    parts = res.get("parts") or {}
    if field in rl.LABELS and field in (parts.get("facts") or {}):
        return parts["facts"][field].get("status", "not_stated")
    if field == "warnings":
        ws = (parts.get("review") or {}).get("warnings", []) + list(res.get("rules") or [])
        return "not_stated" if not ws else ("confirmed" if all(w["status"] == "confirmed" for w in ws) else "unconfirmed")
    if field == "summary":
        rv = parts.get("review") or {}
        return "not_stated" if not rv.get("summary") else ("unconfirmed" if rv.get("summary_note") else "confirmed")
    if field == "fit":
        ft = parts.get("fit") or {}
        items = ft.get("matches", []) + ft.get("concerns", [])
        return "not_stated" if not ft else ("confirmed" if all(i["status"] == "confirmed" for i in items) else "unconfirmed")
    return "not_stated"


def judgeable(res):
    parts, out = res.get("parts") or {}, []
    for f in rl.CHECK_FIELDS:
        if f in rl.LABELS and f in KIND_FACT and f in (parts.get("facts") or {}):
            if parts["facts"][f].get("status") != "invalid":
                out.append(f)
        elif f == "warnings" and "review" in parts:
            out.append(f)
        elif f == "summary" and (parts.get("review") or {}).get("summary"):
            out.append(f)
        elif f == "fit" and "fit" in parts:
            out.append(f)
    return out


KIND_FACT = set(rl.KIND)


def api_check_next(req):
    skip = req.arg("skip")
    for r in sql("SELECT site, job_id FROM results ORDER BY RANDOM() LIMIT 40"):
        if f"{r['site']}|{r['job_id']}" == skip:
            continue
        res = load_result(r["site"], r["job_id"])
        if not res:
            continue
        marks = {c["field"]: c["verdict"] for c in sql("SELECT field, verdict FROM checks WHERE site=? AND job_id=?",
                                                       (r["site"], r["job_id"]))}
        fields = judgeable(res)
        if any(f not in marks for f in fields):
            job = jc.fetch_jobs(r["site"], [r["job_id"]], desc=True).get(r["job_id"]) or {}
            return {"site": r["site"], "job_id": r["job_id"], "title": job.get("title", ""), "company": job.get("company", ""),
                    "text": jc.plain(job.get("description", ""))[:20000], "result": res, "fields": fields, "marks": marks}
    return {"empty": True}


def api_check(req):
    site, jid, field = str(req.body.get("site") or ""), str(req.body.get("job_id") or ""), str(req.body.get("field") or "")
    verdict = str(req.body.get("verdict") or "")
    if field not in rl.CHECK_FIELDS or verdict not in ("right", "wrong", "clear"):
        raise HttpError(400, "bad field or verdict")
    res = load_result(site, jid)
    if not res:
        raise HttpError(404, "That advert has not been read")
    if verdict == "clear":
        sql("DELETE FROM checks WHERE site=? AND job_id=? AND field=?", (site, jid, field))
    else:
        sql("INSERT OR REPLACE INTO checks(site, job_id, field, verdict, at, status) VALUES (?,?,?,?,?,?)",
            (site, jid, field, verdict, jc.now_iso(), field_status(res, field)))
    return {"ok": True}


def api_accuracy(req):
    agg = {}
    for x in sql("SELECT field, status, verdict, COUNT(*) n FROM checks GROUP BY field, status, verdict"):
        a = agg.setdefault(x["field"], {"right": 0, "wrong": 0, "c_right": 0, "c_wrong": 0})
        a[x["verdict"]] += x["n"]
        if x["status"] == "confirmed":
            a["c_" + x["verdict"]] += x["n"]
    out = []
    for f in rl.CHECK_FIELDS:
        a = agg.get(f, {"right": 0, "wrong": 0, "c_right": 0, "c_wrong": 0})
        n, cn = a["right"] + a["wrong"], a["c_right"] + a["c_wrong"]
        acc = round(100 * a["right"] / n) if n else None
        out.append({"field": f, "label": rl.LABELS[f], "n": n, "right": a["right"], "wrong": a["wrong"], "accuracy": acc,
                    "confirmed_n": cn, "confirmed_accuracy": round(100 * a["c_right"] / cn) if cn else None,
                    "advice": ("too few marks yet" if n < 10 else ("fine to trust" if acc >= 90 else ("use with care" if acc >= 75 else "check by hand")))})
    return {"fields": out, "total": sum(o["n"] for o in out)}


ROUTES = jc.base_routes(KEY, summary_cards)
ROUTES["GET"].update({"/api/status": api_status, "/api/profile": api_profile_get, "/api/plan": api_plan,
                      "/api/batch/status": api_batch_status, "/api/job": api_job, "/api/results": api_results,
                      "/api/check/next": api_check_next, "/api/accuracy": api_accuracy})
ROUTES["POST"].update({"/api/profile": api_profile_set, "/api/batch/start": api_batch_start,
                       "/api/batch/stop": api_batch_stop, "/api/read": api_read, "/api/check": api_check})


def init_app(root=None):
    scripts = jc.find_scripts(root, HERE)
    jc.init(scripts, HERE)
    return scripts


def main(argv=None):
    ap = argparse.ArgumentParser(description="AI Job Reader")
    ap.add_argument("--root", help="use PATH/site-scraping-scripts instead of this folder's parent (for testing)")
    ap.add_argument("--selftest", action="store_true", help="run the built-in checks with temporary data and no network")
    args = ap.parse_args(argv)
    if args.selftest:
        import selftest
        return selftest.run(sys.modules[__name__], args.root)
    init_app(args.root)
    refresh_waiting()
    return jc.serve(KEY, PORT, ROUTES, STATIC, PAGES)


if __name__ == "__main__":
    sys.exit(main())
