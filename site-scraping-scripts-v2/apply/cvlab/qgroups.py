"""The unanswered questions, grouped by meaning. A group is the same question worded differently. Only EXACT matches of a tidied form are
merged (same words after known synonyms, same yes/no polarity, same countries, same numbers, same kind of box), so a wrong merge is
much rarer than a missed one. Negated and country-specific questions never share a group."""
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

from . import core, facts

PHRASES = [
    (r"\bfirst name\b|\bgiven names?\b|\bforenames?\b|\bchristian name\b", " firstname "),
    (r"\blast name\b|\bsurname\b|\bfamily name\b", " lastname "),
    (r"\be-?mail( address)?\b", " email "),
    (r"\b(mobile|cell|telephone|contact) ?(phone )?(number|no)\b|\bphone number\b|\bmobile phone\b|\bcell phone\b|\btelephone\b|\bmobile\b|\bphone\b", " phone "),
    (r"\bpost ?codes?\b|\bpostal codes?\b|\bzip( codes?)?\b", " postcode "),
    (r"\blinkedin( profile| url)?\b", " linkedin "),
    (r"\bdate of birth\b|\bbirth ?date\b|\bdob\b", " dob "),
    (r"\bright to work\b|\b(legally|lawfully) (entitled|permitted|allowed|authori[sz]ed|eligible|able) to work\b|\b(authori[sz]ed|eligible|permitted|entitled|allowed) to work\b", " rtw "),
    (r"\bvisa sponsorship\b|\bsponsorship\b|\bsponsor\b|\b(require|need) (a |an )?(work )?(visa|permit)\b|\bwork (visa|permit)\b", " sponsor "),
    (r"\bhow did you (first )?(hear|find out) about (us|this \w+|the \w+)\b|\bwhere did you (first )?hear about (us|this \w+)\b", " heardabout "),
    (r"\bu\.?k\.?\b|\bunited kingdom\b|\bgreat britain\b|\bbritain\b", " c_uk "),
    (r"\bu\.?s\.?a?\.?\b(?=[ ?,.)]|$)|\bunited states( of america)?\b", " c_us "),
    (r"\be\.?u\.?\b|\beuropean union\b|\beea\b", " c_eu "),
]
NEG = {"not", "no", "never", "cannot", "dont", "doesnt", "isnt", "arent", "unable", "without", "non", "neither", "nor", "wont", "cant", "didnt"}
DROP = set("please enter your you the a an do does did are is am have has will would can could of to in on for with and or if any we our what which how tell give provide select state kindly "
           "required optional mandatory field choose pick indicate confirm that this these those be been being at by from as it its into about us".split())


def _clean(label):
    s = (label or "").replace("’", "'").replace("‘", "'")
    s = re.sub(r"\((required|optional|mandatory)\)|\*", " ", s, flags=re.I)
    us = bool(re.search(r"\bU\.?S\.?A?\b", s))                          # an upper-case US is the country; 'us' is the pronoun
    s = s.lower()
    if us:
        s = re.sub(r"\bu\.?s\.?a?\b", " c_us ", s)
    s = re.sub(r"n't\b", "nt", s)
    for pat, rep in PHRASES:
        s = re.sub(pat, rep, s)
    return s


def signature(label, kind=""):
    toks = re.findall(r"[a-z0-9_+#]+", _clean(label))
    neg = any(t in NEG for t in toks)
    keep = sorted({t for t in toks if t not in DROP and t not in NEG})
    return f"{kind or 'text'}|{'NOT|' if neg else ''}{' '.join(keep)}"


def _category(label, kind, company_names=()):
    from_apply = None
    try:
        if str(core.APPLY) not in sys.path:
            sys.path.insert(0, str(core.APPLY))
            sys.path.insert(0, str(core.ROOT))
        import apply as ap
        from_apply = ap
    except Exception:
        pass
    if kind == "file":
        return "file", ""
    if facts.DECLARATION.search(facts.clean_label(label)) or (from_apply and from_apply.is_declaration_or_signature(label)):
        return "declaration", ""
    f = facts.suggest(label, kind)
    if f:
        return "fact", f
    if kind == "written" or (from_apply and from_apply.is_employer_specific(label)):
        return "company_written", ""
    return "reusable", ""


CATEGORY_LABEL = {"fact": "Facts about me", "reusable": "Answers I can reuse", "company_written": "Written answers for one company",
                  "file": "Files", "declaration": "Declarations (never ticked for you)"}


def load(apply_db=None):
    """Reads apply.sqlite read only -> list of dicts {key, field, label, kind, required, options, company}"""
    p = Path(apply_db or os.environ.get("APPLY_DB") or core.APPLY / "apply.sqlite")
    if not p.exists():
        return [], {}
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        jobs = {r["key"]: dict(r) for r in c.execute("SELECT key, company, title, deadline FROM jobs")}
        qs = [dict(r) for r in c.execute("SELECT key, field, label, kind, required, options FROM questions")]
        ans = {(r["scope"], r["qtext"]): r["answer"] for r in c.execute("SELECT scope, qtext, answer FROM answers")}
    finally:
        c.close()
    return [dict(q, company=jobs.get(q["key"], {}).get("company", "")) for q in qs if q["key"] in jobs], {"jobs": jobs, "answers": ans}


def build(questions=None, ctx=None, today=None):
    """-> list of groups, biggest first: {gid, sig, kind, category, fact, wordings: [(label, n_jobs)], jobs: set, required_jobs: set}"""
    if questions is None:
        questions, ctx = load()
    c = core.connect()
    try:
        split = {r[0] for r in c.execute("SELECT qtext FROM qgroup_split")}
    finally:
        c.close()
    today = today or core.today()
    open_jobs = {k for k, j in (ctx or {}).get("jobs", {}).items() if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", j.get("deadline") or "") or j["deadline"] >= today}
    groups = {}
    for q in questions:
        if q["key"] not in open_jobs and ctx:
            continue
        norm_label = core.norm(q["label"])
        sig = signature(q["label"], q["kind"])
        if norm_label in split:
            sig += "|SPLIT|" + norm_label
        g = groups.setdefault(sig, {"sig": sig, "gid": "q" + core.sha(sig, n=10), "kind": q["kind"], "wordings": Counter(), "jobs": set(), "required_jobs": set(), "options": Counter()})
        g["wordings"][q["label"].strip()] += 1
        g["jobs"].add(q["key"])
        if q.get("required"):
            g["required_jobs"].add(q["key"])
        try:
            for o in json.loads(q.get("options") or "[]")[:40]:
                g["options"][str(o)] += 1
        except ValueError:
            pass
    out = []
    for g in groups.values():
        top = g["wordings"].most_common(1)[0][0]
        cat, fk = _category(top, g["kind"])
        g.update(category=cat, fact=fk, label=top, wordings=g["wordings"].most_common(), n_questions=sum(g["wordings"].values()))
        out.append(g)
    out.sort(key=lambda g: (-len(g["jobs"]), g["label"].lower()))
    return out


def stored_answers():
    c = core.connect()
    try:
        return {r["gid"]: dict(r) for r in c.execute("SELECT * FROM qgroup_answer")}
    finally:
        c.close()


def answered(g, ans, me):
    """Has this group got an answer we would use? (a typed answer, or a fact that is set and may be used for it)"""
    if g["gid"] in ans and (ans[g["gid"]]["answer"] or "").strip():
        return True
    if g["category"] == "fact" and g["fact"]:
        return bool(facts.resolve(me, g["fact"], g["label"], g["kind"]))
    return False


def readiness(groups, me=None, extra=()):
    """-> (jobs fully ready, total jobs, {gid: jobs that become ready if only this group is answered})"""
    me = me if me is not None else facts.load()
    ans = stored_answers()
    need = defaultdict(set)                                  # job -> groups still unanswered that block it
    jobs = set()
    for g in groups:
        for j in g["required_jobs"]:
            jobs.add(j)
            if g["category"] in ("file", "declaration"):
                continue                                     # these wait for you at the form; they do not block 'ready to fill'
            if g["gid"] not in extra and not answered(g, ans, me):
                need[j].add(g["gid"])
        jobs |= g["jobs"]
    ready = {j for j in jobs if not need.get(j)}
    impact = Counter()
    for j, gs in need.items():
        if len(gs) == 1:
            impact[next(iter(gs))] += 1
    return len(ready), len(jobs), impact


def answer_group(gid, answer, groups=None):
    """Save one answer for every wording in the group. Facts are not answered here (set them in About me). -> number of wordings saved"""
    groups = groups or build()
    g = next((x for x in groups if x["gid"] == gid), None)
    if not g:
        raise KeyError(gid)
    if g["category"] in ("declaration", "file"):
        raise ValueError("Declarations and files are never answered for you.")
    if g["category"] == "fact":
        raise ValueError("This is a fact about you. Set it in About me.")
    answer = (answer or "").strip()
    if not answer:
        raise ValueError("Write an answer first.")
    c = core.connect()
    try:
        c.execute("INSERT OR REPLACE INTO qgroup_answer VALUES(?,?,?,?,?)", (gid, g["label"], g["kind"], answer, core.now()))
        c.commit()
    finally:
        c.close()
    n = 0
    if g["category"] == "reusable":
        import apply as ap
        a = ap.db()
        try:
            for label, _ in g["wordings"]:
                a.execute("INSERT OR REPLACE INTO answers VALUES('*',?,?,?)", (ap.norm(label), answer, core.now()))
                n += 1
            a.commit()
        finally:
            a.close()
    return n


def split_out(label):
    c = core.connect()
    try:
        c.execute("INSERT OR REPLACE INTO qgroup_split VALUES(?,?)", (core.norm(label), core.now()))
        c.commit()
    finally:
        c.close()
