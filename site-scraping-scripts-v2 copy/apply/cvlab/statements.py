"""Statements: small claims, one each. Only CONFIRMED ones can reach a CV, a letter or an answer.

A confirmed statement stays usable only while its text is exactly the text that was confirmed (a fingerprint is stored). Editing
it makes it unconfirmed. There is no override anywhere. Everything imported starts unconfirmed."""
import json
import re

from . import core, facts, fields, textutil

SECTION_ORDER = ["Education", "Experience", "Projects & Publications", "Skills", "Other"]
STATES = ("unconfirmed", "confirmed", "rejected")


def _j(v, d):
    try:
        return json.loads(v) if isinstance(v, str) else (v if v is not None else d)
    except ValueError:
        return d


def row(r):
    d = dict(r)
    for k, dflt in (("tags", []), ("numbers", []), ("flags", []), ("meta", {})):
        d[k] = _j(d.get(k), dflt)
    return d


def fingerprint(d):
    meta = d["meta"] if isinstance(d.get("meta"), dict) else _j(d.get("meta"), {})
    keep = {k: meta.get(k, "") for k in ("org", "role", "place", "dates", "label")}
    return core.sha(d["kind"], d["text"] or "", d.get("short") or "", d.get("long") or "", d.get("item_id") or "", keep, n=20)


def usable(d):
    """True only for a statement that is confirmed AND unchanged since it was confirmed."""
    return d["state"] == "confirmed" and bool(d.get("confirmed_hash")) and d["confirmed_hash"] == fingerprint(d)


def all_rows(c=None):
    own = c is None
    c = c or core.connect()
    try:
        return [row(r) for r in c.execute("SELECT * FROM statements ORDER BY sort, created_at, id")]
    finally:
        if own:
            c.close()


def confirmed(c=None):
    """Every statement that may be used. The ONLY way other modules read statements for output."""
    return [d for d in all_rows(c) if usable(d)]


def get(sid, c=None):
    own = c is None
    c = c or core.connect()
    try:
        r = c.execute("SELECT * FROM statements WHERE id=?", (sid,)).fetchone()
        return row(r) if r else None
    finally:
        if own:
            c.close()


# ------------------------------------------------------------------ changing statements
def wordings_ok(text, short="", long=""):
    """Short and long wordings must say the SAME thing: same numbers, mostly the same words. Otherwise it is a different statement."""
    base_n, base_w = set(textutil.numbers(text)), textutil.content_words(text)
    for label, w in (("short", short), ("long", long)):
        if not (w or "").strip():
            continue
        if set(textutil.numbers(w)) != base_n:
            return False, f"The {label} wording has different numbers from the main wording. A different claim must be its own statement."
        ws = textutil.content_words(w)
        if base_w and ws and textutil.jaccard(base_w, ws) < 0.3 and not (ws <= base_w or base_w <= ws):
            return False, f"The {label} wording says something different from the main wording. Make it its own statement."
    return True, ""


def _derive(text, short, long):
    return sorted(set(textutil.numbers(text)) | set(textutil.numbers(short)) | set(textutil.numbers(long)))


def add(kind, text, section="", item_id="", tags=None, short="", long="", source="manual", meta=None, import_key=None, sid=None,
        sort=None, flags=None, group_id="", confirm=False, c=None):
    own = c is None
    c = c or core.connect()
    try:
        text = (text or "").strip()
        if kind not in ("summary", "item", "bullet", "skill"):
            raise ValueError("kind must be summary, item, bullet or skill")
        if not text:
            raise ValueError("A statement needs some text.")
        ok, why = wordings_ok(text, short, long)
        if not ok:
            raise ValueError(why)
        sid = sid or core.uid("s")
        if sort is None:
            sort = (c.execute("SELECT COALESCE(MAX(sort),0)+10 FROM statements").fetchone()[0])
        tags = tags if tags is not None else fields.tags_for_text(text)
        c.execute("INSERT INTO statements(id,kind,section,item_id,text,short,long,tags,numbers,state,group_id,flags,source,import_key,sort,meta,"
                  "confirmed_hash,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,'unconfirmed',?,?,?,?,?,?,'',?,?)",
                  (sid, kind, section, item_id, text, short.strip(), long.strip(), json.dumps(tags), json.dumps(_derive(text, short, long)),
                   group_id or sid, json.dumps(flags or []), source, import_key, sort, json.dumps(meta or {}), core.now(), core.now()))
        if confirm:
            _confirm(c, sid)
        c.commit()
        return sid
    finally:
        if own:
            c.close()


def edit(sid, c=None, **ch):
    """Change text, short, long, tags, section, item_id, meta. Changing anything a reader would see makes it unconfirmed again."""
    own = c is None
    c = c or core.connect()
    try:
        d = get(sid, c)
        if not d:
            raise KeyError(sid)
        new = dict(d)
        for k in ("text", "short", "long", "section", "item_id"):
            if k in ch and ch[k] is not None:
                new[k] = ch[k].strip() if isinstance(ch[k], str) else ch[k]
        if "meta" in ch and ch["meta"] is not None:
            new["meta"] = {**d["meta"], **ch["meta"]}
        if "tags" in ch and ch["tags"] is not None:
            new["tags"] = sorted({t.strip().lower() for t in ch["tags"] if t.strip()})
        if not new["text"]:
            raise ValueError("A statement needs some text.")
        ok, why = wordings_ok(new["text"], new["short"], new["long"])
        if not ok:
            raise ValueError(why)
        changed = fingerprint(new) != fingerprint(d)
        state = "unconfirmed" if (changed and d["state"] == "confirmed") else d["state"]
        c.execute("UPDATE statements SET text=?,short=?,long=?,section=?,item_id=?,tags=?,numbers=?,meta=?,state=?,confirmed_hash=?,updated_at=? WHERE id=?",
                  (new["text"], new["short"], new["long"], new["section"], new["item_id"], json.dumps(new["tags"]),
                   json.dumps(_derive(new["text"], new["short"], new["long"])), json.dumps(new["meta"]), state,
                   d["confirmed_hash"] if state == "confirmed" else "", core.now(), sid))
        if changed and d["state"] == "confirmed":
            core.log(c, f"statement {sid} edited, so it is unconfirmed again")
        c.commit()
        return state
    finally:
        if own:
            c.close()


def _confirm(c, sid):
    r = c.execute("SELECT * FROM statements WHERE id=?", (sid,)).fetchone()
    d = row(r)
    c.execute("UPDATE statements SET state='confirmed', confirmed_hash=?, confirmed_at=?, updated_at=? WHERE id=?",
              (fingerprint(d), core.now(), core.now(), sid))


def set_state(sid, state, c=None):
    if state not in STATES:
        raise ValueError("bad state")
    own = c is None
    c = c or core.connect()
    try:
        if not c.execute("SELECT 1 FROM statements WHERE id=?", (sid,)).fetchone():
            raise KeyError(sid)
        if state == "confirmed":
            _confirm(c, sid)
        else:
            c.execute("UPDATE statements SET state=?, confirmed_hash='', updated_at=? WHERE id=?", (state, core.now(), sid))
        c.commit()
    finally:
        if own:
            c.close()


def set_states(ids, state):
    c = core.connect()
    try:
        for i in ids:
            set_state(i, state, c)
    finally:
        c.close()


# ------------------------------------------------------------------ groups: the same claim in different words
def set_group(ids):
    c = core.connect()
    try:
        ids = list(ids)
        if len(ids) > 1:
            for i in ids[1:]:
                c.execute("UPDATE statements SET group_id=? WHERE id=?", (ids[0], i))
            c.commit()
    finally:
        c.close()


def ungroup(sid):
    c = core.connect()
    try:
        c.execute("UPDATE statements SET group_id=id WHERE id=?", (sid,))
        c.commit()
    finally:
        c.close()


def auto_group(c=None):
    """Put statements that plainly say the same thing (same numbers, 60% of the same words) in one group. Conservative; never merges
    different numbers. Never touches a statement the user has already grouped by hand."""
    own = c is None
    c = c or core.connect()
    try:
        rows = [d for d in all_rows(c) if d["kind"] in ("bullet", "summary", "skill") and d["state"] != "rejected"]
        n = 0
        for i, a in enumerate(rows):
            for b in rows[i + 1:]:
                if a["kind"] != b["kind"] or a["group_id"] == b["group_id"] or b["group_id"] != b["id"]:
                    continue
                if a["numbers"] != b["numbers"] or a["item_id"] != b["item_id"]:
                    continue
                if textutil.jaccard(textutil.content_words(a["text"]), textutil.content_words(b["text"])) >= 0.6:
                    c.execute("UPDATE statements SET group_id=? WHERE id=?", (a["group_id"], b["id"]))
                    b["group_id"] = a["group_id"]
                    n += 1
        c.commit()
        return n
    finally:
        if own:
            c.close()


# ------------------------------------------------------------------ import from cv.json and master_profile.md
SUMMARY_TAGS = {"tech_ai_policy": ["technology", "policy"], "public_policy_government": ["policy"], "economics_finance_data": ["finance", "research"],
                "research_analysis": ["research"], "security_risk": ["security"]}
_MARK = re.compile(r"\b(CONFLICT|CONFIRM)\b")


def _variants(v):
    if isinstance(v, str):
        return [v]
    return [x for x in (v or []) if isinstance(x, str) and x.strip()]


def _split_variants(vs):
    """Variants that say the same thing become ONE statement (shortest = short, longest = long); different things stay apart.
    -> [(text, short, long)]"""
    clusters = []
    for v in vs:
        for cl in clusters:
            a = cl[0]
            if textutil.numbers(a) == textutil.numbers(v) and textutil.jaccard(textutil.content_words(a), textutil.content_words(v)) >= 0.35:
                cl.append(v)
                break
        else:
            clusters.append([v])
    out = []
    for cl in clusters:
        main = cl[0]
        short = min(cl, key=len) if len(cl) > 1 and min(cl, key=len) != main else ""
        long = max(cl, key=len) if len(cl) > 1 and max(cl, key=len) != main else ""
        out.append((main, short, long))
    return out


def import_cv_json(cv, c):
    n_new = 0
    for name, text in (cv.get("summaries") or {}).items():
        ik = f"cv:summary:{name}"
        if not c.execute("SELECT 1 FROM statements WHERE import_key=?", (ik,)).fetchone():
            add("summary", text, section="Summary", tags=SUMMARY_TAGS.get(name) or ([name] if name in fields.RX else fields.tags_for_text(text)), source="import:cv.json",
                meta={"name": name}, import_key=ik, sid="s" + core.sha(ik, n=10), c=c)
            n_new += 1
    for sec in cv.get("sections") or []:
        title = sec.get("title", "Other")
        for it in sec.get("items") or []:
            org = it.get("org", "")
            ik = f"cv:item:{title}:{org}:{it.get('role', '')}"
            iid = "s" + core.sha(ik, n=10)
            label = ", ".join(x for x in (it.get("role"), org) if x) or org
            if not c.execute("SELECT 1 FROM statements WHERE import_key=?", (ik,)).fetchone():
                add("item", label or "Item", section=title, tags=[], source="import:cv.json", import_key=ik, sid=iid,
                    meta={k: it.get(k, "") for k in ("org", "role", "place", "dates")} | {"reorder": bool(sec.get("reorder"))}, c=c)
                n_new += 1
            for slot, variants in enumerate(it.get("bullets") or []):
                vs = _variants(variants)
                parts = _split_variants(vs)
                gid = None
                for j, (text, short, long) in enumerate(parts):
                    bk = f"cv:bullet:{title}:{org}:{slot}:{j}"
                    sid = "s" + core.sha(bk, n=10)
                    if c.execute("SELECT 1 FROM statements WHERE import_key=?", (bk,)).fetchone():
                        gid = gid or c.execute("SELECT group_id FROM statements WHERE import_key=?", (bk,)).fetchone()[0]
                        continue
                    flags = []
                    if len(parts) > 1:
                        flags.append({"kind": "CONFLICT", "reason": "The CV file holds more than one version of this bullet and they say different things. Pick the one that is true; reject the other."})
                    add("bullet", text, section=title, item_id=iid, short=short, long=long, source="import:cv.json", import_key=bk, sid=sid,
                        group_id=gid or sid, flags=flags, c=c)
                    gid = gid or sid
                    n_new += 1
    for k, sk in enumerate(cv.get("skills") or []):
        label = sk.get("label", "")
        parts = _split_variants(_variants(sk.get("variants")))
        gid = None
        for j, (text, short, long) in enumerate(parts):
            ik = f"cv:skill:{label}:{j}"
            sid = "s" + core.sha(ik, n=10)
            if c.execute("SELECT 1 FROM statements WHERE import_key=?", (ik,)).fetchone():
                continue
            fl = [{"kind": "CONFLICT", "reason": "The CV file holds more than one skills line with different contents. Pick the true one."}] if len(parts) > 1 else []
            tags = sorted(set(fields.tags_for_text(text)))
            add("skill", text, section="Skills", short=short, long=long, source="import:cv.json", import_key=ik, sid=sid, meta={"label": label},
                tags=tags, group_id=gid or sid, flags=fl, c=c)
            gid = gid or sid
            n_new += 1
    return n_new


def _clean_md(s):
    s = re.sub(r"\[(V1|V2|BOTH)( only)?\]", "", s)
    s = re.sub(r"\b(CONFIRM|CONFLICT)\b[^.]*\.?", "", s)
    return re.sub(r"[*_`]+", "", s).strip(" -.\t")


def import_profile_md(md, c):
    """Marks statements near CONFIRM / CONFLICT lines with the reason, and imports profile bullets the CV file does not have (unconfirmed)."""
    existing = all_rows(c)
    items = [d for d in existing if d["kind"] == "item"]
    n_new = n_flag = 0
    section, item_id = "", ""
    for ln in md.splitlines():
        if ln.startswith("## "):
            section, item_id = ln[3:].strip(), ""
            continue
        low = section.lower()
        if not re.search(r"education|experience|project|publication|skill|language|activit|interest|volunt|award", low):
            continue
        mh = re.match(r"\*\*(.+?)\*\*", ln.strip())
        if mh and not ln.lstrip().startswith("-"):
            org = core.norm(mh.group(1))
            item_id = next((i["id"] for i in items if org and (core.norm(i["meta"].get("org", "")) in org or org in core.norm(i["meta"].get("org", ""))) and core.norm(i["meta"].get("org", ""))), "")
            continue
        if not ln.lstrip().startswith("- "):
            continue
        body = ln.lstrip()[2:]
        marker = _MARK.search(body)
        text = _clean_md(body)
        if marker:
            versions = {m[1]: m[2] for m in re.finditer(r"V(\d)\s*(?:[:\s]\s*)?[\"“]([^\"”]{8,})[\"”]", body)}
            tw = textutil.content_words(body)
            best, bs = None, 0.0
            for d in existing:
                if d["kind"] not in ("bullet", "skill", "summary", "item"):
                    continue
                s = len(textutil.content_words(d["text"]) & tw) / (len(textutil.content_words(d["text"])) or 1)
                if item_id and d["item_id"] == item_id:
                    s += 0.15
                if s > bs:
                    best, bs = d, s
            if best and bs >= 0.35:
                flag = {"kind": marker.group(1), "reason": re.sub(r"[*_`]+", "", body).strip(), "versions": versions, "source": "master_profile.md"}
                if flag["reason"] not in [f.get("reason") for f in best["flags"]]:
                    c.execute("UPDATE statements SET flags=? WHERE id=?", (json.dumps(best["flags"] + [flag]), best["id"]))
                    best["flags"].append(flag)
                    n_flag += 1
            continue
        if len(text) < 25 or re.match(r"(modules|languages?):", text, re.I) and False:
            continue
        ik = "md:" + core.sha(core.norm(text), n=12)
        if c.execute("SELECT 1 FROM events WHERE what=?", ("mdseen:" + ik,)).fetchone():
            continue                                       # already looked at on an earlier import (the statement may have been edited since)
        c.execute("INSERT INTO events VALUES(?,?)", (core.now(), "mdseen:" + ik))
        tw = textutil.content_words(text)
        dup = any(textutil.jaccard(tw, textutil.content_words(d["text"])) >= 0.5 for d in existing if d["kind"] in ("bullet", "skill"))
        if dup:
            continue
        if c.execute("SELECT 1 FROM statements WHERE import_key=?", (ik,)).fetchone():
            continue
        kind = "skill" if "skill" in low or "language" in low else "bullet"
        sec = next((i["section"] for i in items if i["id"] == item_id), "Skills" if kind == "skill" else "Other")
        sid = add(kind, text, section=sec, item_id=item_id if kind == "bullet" else "", source="import:master_profile.md", import_key=ik, sid="s" + core.sha(ik, n=10),
                  meta={"label": ""} if kind == "skill" else {}, flags=[{"kind": "NOTE", "reason": "Only in master_profile.md, not in the CV file. Check it is true and where it belongs."}], c=c)
        existing.append(get(sid, c))
        n_new += 1
    return n_new, n_flag


def import_all(cv_path=None, profile_path=None):
    """Safe to run twice: rows that exist are left exactly as they are (edits and confirmations survive). One transaction."""
    from pathlib import Path
    me = core.APPLY / "me"
    cv_path = Path(cv_path or __import__("os").environ.get("DESK_CV") or me / "cv.json")
    profile_path = Path(profile_path or __import__("os").environ.get("DESK_PROFILE") or me / "master_profile.md")
    cv = core.read_json(cv_path, None)
    md = profile_path.read_text(encoding="utf-8-sig") if profile_path.exists() else ""
    c = core.connect()
    rep = {"cv_found": cv is not None, "profile_found": bool(md), "new_from_cv": 0, "new_from_profile": 0, "flagged": 0}
    try:
        c.execute("BEGIN IMMEDIATE")
        try:
            if cv:
                rep["new_from_cv"] = import_cv_json(cv, c)
            if md:
                rep["new_from_profile"], rep["flagged"] = import_profile_md(md, c)
            core.log(c, f"import: {rep}")
            c.commit()
        except BaseException:
            c.rollback()
            raise
    finally:
        c.close()
    return rep


# ------------------------------------------------------------------ what is confirmed, what is missing
def counts():
    out = {}
    for d in all_rows():
        sec = d["section"] or "Other"
        o = out.setdefault(sec, {"confirmed": 0, "unconfirmed": 0, "rejected": 0, "total": 0})
        st = "confirmed" if usable(d) else ("rejected" if d["state"] == "rejected" else "unconfirmed")
        o[st] += 1
        o["total"] += 1
    return out


def blockers():
    """Plain sentences about why a CV cannot be built (or is thin) yet."""
    rows = all_rows()
    out = []
    if not rows:
        return ["There are no statements yet. Import your CV file, or add one by hand."]
    for title in ("Summary", "Education", "Experience"):
        sec = [d for d in rows if (d["section"] or "Other") == title and d["state"] != "rejected"]
        ok = [d for d in sec if usable(d)]
        if not ok:
            waiting = len(sec)
            out.append(f"Nothing under {title} is confirmed yet" + (f" ({waiting} waiting for you)." if waiting else " and there is nothing to confirm. Add one."))
    return out


def can_build():
    return any(usable(d) for d in all_rows())


def confirmed_cv_json():
    """A cv.json-shaped dict made ONLY from confirmed statements. Older code that reads 'the CV file' is pointed here, so it cannot leak."""
    rows = all_rows()
    ok = [d for d in rows if usable(d)]
    me = facts.load()
    out = {"header": facts.cv_header(me), "summaries": {}, "sections": [], "skills": []}
    for d in ok:
        if d["kind"] == "summary":
            out["summaries"][d["meta"].get("name") or d["id"]] = d["text"]
    items = {d["id"]: d for d in ok if d["kind"] == "item"}
    by_sec = {}
    for it in items.values():
        by_sec.setdefault(it["section"] or "Other", []).append(it)
    for title in sorted(by_sec, key=lambda t: SECTION_ORDER.index(t) if t in SECTION_ORDER else 99):
        its = []
        for it in by_sec[title]:
            m = it["meta"]
            its.append({"org": m.get("org", ""), "role": m.get("role", ""), "place": m.get("place", ""), "dates": m.get("dates", ""),
                        "bullets": [[b["text"]] for b in ok if b["kind"] == "bullet" and b["item_id"] == it["id"]]})
        out["sections"].append({"title": title, "reorder": any(i["meta"].get("reorder") for i in by_sec[title]), "items": its})
    for d in ok:
        if d["kind"] == "skill":
            out["skills"].append({"label": d["meta"].get("label", ""), "variants": [d["text"]]})
    return out


def confirmed_text():
    """Plain text of every confirmed statement, for fact checking and prompts."""
    return "\n".join(d["text"] + ((" " + d["long"]) if d["long"] else "") for d in confirmed())


# ------------------------------------------------------------------ "help me write one"
HELP_QUESTIONS = [
    ("what", "What did you do? One sentence, in your own words.", True),
    ("where", "Where was it? (the job, project or course)", False),
    ("result", "What came of it? Only add a number if it is exactly true.", False),
    ("tools", "Which tools or methods did you use? (optional)", False),
]


def from_answers(ans, item_id="", section=""):
    """Builds ONE unconfirmed statement from the person's own words. Nothing is added or reworded."""
    what = (ans.get("what") or "").strip()
    if not what:
        raise ValueError("Say what you did first.")
    parts = [what.rstrip(".") + "."]
    if (ans.get("result") or "").strip():
        parts.append(ans["result"].strip().rstrip(".") + ".")
    if (ans.get("tools") or "").strip():
        parts.append("Tools: " + ans["tools"].strip().rstrip(".") + ".")
    return add("bullet", " ".join(parts), section=section, item_id=item_id, source="manual:help", flags=[{"kind": "NOTE", "reason": "Written by you. Confirm it when you have checked it."}])


def tidy_is_safe(original, suggestion):
    """A suggestion from the AI is only shown when it adds no number, no skill word and no new capitalised name."""
    if set(textutil.numbers(suggestion)) - set(textutil.numbers(original)):
        return False, "it adds a number"
    new_words = textutil.words(suggestion) - textutil.words(original)
    if new_words & textutil.SKILLS:
        return False, "it adds a skill"
    caps = set(re.findall(r"\b[A-Z][a-zA-Z]{2,}\b", suggestion)) - set(re.findall(r"\b[A-Z][a-zA-Z]{2,}\b", original))
    caps = {w for w in caps if w.lower() not in textutil.STOP and w.lower() not in original.lower()}
    if caps - {"The", "This", "These", "Led", "Built", "Used"}:
        return False, "it adds a name"
    if len(textutil.content_words(suggestion) - textutil.content_words(original)) > max(3, len(textutil.content_words(original)) // 3):
        return False, "it adds too many new words"
    return True, ""


def ai_tidy(sid):
    """-> (suggestion or None, note). Only a suggestion; the person must approve it by editing the statement."""
    d = get(sid)
    if not d:
        return None, "No such statement."
    try:
        import sys
        sys.path.insert(0, str(core.ROOT / "ai"))
        import ai_client
        out = ai_client.ask(f"Tidy the grammar of this CV line. Do not add or change any fact, number, tool, name or claim. Return only the line.\n\n{d['text']}",
                            feature="cvlab_tidy", cache=False)
    except Exception as ex:
        return None, f"The AI helper is not available ({type(ex).__name__})."
    out = (out or "").strip().strip('"')
    ok, why = tidy_is_safe(d["text"], out)
    return (out, "") if ok and out else (None, f"The suggestion was thrown away because {why or 'it was empty'}.")
