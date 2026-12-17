"""Reusable written answers ('tell us about a time ...'), built from confirmed statements, written or approved by the person.
An answer that names an employer, product or role is locked to that employer. A matching answer is only OFFERED; it is never filled."""
import json
import re

from . import core, letters, statements, textutil

KINDS = {
    "about_a_time": r"tell us about a time|describe a time|give (us )?an example of (a time|when)|example of (a time )?when|situation where|tell us about an? (occasion|experience|instance)|time when you",
    "teamwork": r"\bteam ?work\b|work(ed|ing)? (as part of |in )a team|collaborat\w+",
    "leadership": r"\bleadership\b|\blead (a|the) team|led a team|took the lead",
    "challenge": r"(biggest|greatest|most significant) (challenge|achievement|accomplishment)|overcame|difficult (situation|problem)|setback|failure",
    "why_this_work": r"why (do you want to|are you interested in|this (kind|type|area|field|sector)|are you applying to) .{0,40}(work|career|role|policy|finance|consulting|research|sector|industry|field)|what (attracts|interests|draws|motivates) you to .{0,40}(work|career|field|sector|industry)",
    "strengths": r"\bstrengths?\b|what makes you (a good|suitable|right)|why should we (hire|choose|select) you",
}
KIND_LABEL = {"about_a_time": "Tell us about a time", "teamwork": "Teamwork", "leadership": "Leadership", "challenge": "A challenge or achievement",
              "why_this_work": "Why this kind of work", "strengths": "Strengths"}


def classify(question):
    q = (question or "").lower()
    if re.search(r"why (us|do you want to (join|work (for|at))|are you applying to (us|\w+)|this (company|firm|organisation|organization|bank)|\w+ ?\?$)", q) and \
            re.search(r"(join|work (for|at)|this (company|firm|organisation|organization)|\bus\b)", q):
        return "company_specific"
    for k, rx in KINDS.items():
        if re.search(rx, q):
            return k
    return ""


def names_employer(text, own_statement_text=None):
    """Capitalised names in the answer that are not in the person's own statements: an employer, product or role belonging to one job."""
    own = core.norm(own_statement_text if own_statement_text is not None else statements.confirmed_text())
    return [e for e in letters._entities(text) if core.norm(e) not in own]


def words(t):
    return len((t or "").split())


def create(title, kind, text, short="", statement_ids=(), employer="", word_limit=None):
    if kind not in KINDS and kind != "other":
        raise ValueError("Unknown kind of answer.")
    if not text.strip():
        raise ValueError("The answer is empty.")
    ents = names_employer(text) + (names_employer(short) if short else [])
    locked = 1 if (employer or ents) else 0
    if ents and not employer:
        raise ValueError(f"This answer names {', '.join(sorted(set(ents))[:3])}. Say which employer it is for, so it is locked to that employer.")
    aid = core.uid("a")
    c = core.connect()
    try:
        c.execute("INSERT INTO answer_bank VALUES(?,?,?,?,?,?,?,?, 'draft','',?,?,?)",
                  (aid, title, kind, text.strip(), short.strip(), json.dumps(list(statement_ids)), employer.strip(), locked, word_limit, core.now(), core.now()))
        c.commit()
        return aid
    finally:
        c.close()


def draft_from_statements(ids):
    """A starting text made only of the person's own confirmed statements, as they are written. The person edits it."""
    by = {d["id"]: d for d in statements.confirmed()}
    return " ".join(by[i]["text"] for i in ids if i in by)


def get(aid):
    c = core.connect()
    try:
        r = c.execute("SELECT * FROM answer_bank WHERE id=?", (aid,)).fetchone()
        return dict(r) if r else None
    finally:
        c.close()


def all_answers():
    c = core.connect()
    try:
        return [dict(r) for r in c.execute("SELECT * FROM answer_bank ORDER BY created_at DESC")]
    finally:
        c.close()


def edit(aid, text=None, short=None, employer=None):
    a = get(aid)
    if not a:
        raise KeyError(aid)
    t = text if text is not None else a["text"]
    s = short if short is not None else a["short"]
    emp = employer if employer is not None else a["employer"]
    ents = names_employer(t) + (names_employer(s) if s else [])
    if ents and not emp:
        raise ValueError(f"This answer names {', '.join(sorted(set(ents))[:3])}. Say which employer it is for.")
    c = core.connect()
    try:
        c.execute("UPDATE answer_bank SET text=?, short=?, employer=?, locked=?, state='draft', approved_hash='', updated_at=? WHERE id=?",
                  (t.strip(), s.strip(), emp.strip(), 1 if (emp or ents) else 0, core.now(), aid))
        c.commit()
    finally:
        c.close()


def approve(aid):
    a = get(aid)
    if not a:
        raise KeyError(aid)
    iss = letters.check(a["text"] + ("\n" + a["short"] if a["short"] else ""), "", a["employer"], "", "")
    if iss:
        raise ValueError(" | ".join(i["reason"] for i in iss))
    c = core.connect()
    try:
        c.execute("UPDATE answer_bank SET state='approved', approved_hash=?, updated_at=? WHERE id=?", (core.sha(a["text"], a["short"], a["employer"], n=20), core.now(), aid))
        c.commit()
    finally:
        c.close()


def is_usable(a):
    if a["state"] != "approved" or a["approved_hash"] != core.sha(a["text"], a["short"], a["employer"], n=20):
        return False
    ids = json.loads(a["statement_ids"] or "[]")
    have = {d["id"] for d in statements.confirmed()}
    return all(i in have for i in ids)


def fit_limit(a, limit=None, unit="words"):
    """The wording of this answer that fits the box, or None. Never cuts a sentence in half."""
    n = (lambda t: words(t)) if unit == "words" else (lambda t: len(t))
    for t in (a["text"], a["short"]):
        if t and (not limit or n(t) <= limit):
            return t
    return None


def offer(question, company, limit=None, unit="words"):
    """Approved answers for this kind of question that may be used for this employer. Offered for the person to approve for THIS job; never filled."""
    kind = classify(question)
    out = []
    if not kind or kind == "company_specific":
        return out
    ck = core.company_key(company)
    for a in all_answers():
        if a["kind"] != kind or not is_usable(a):
            continue
        if a["locked"] and core.company_key(a["employer"]) != ck:
            continue
        t = fit_limit(a, limit, unit)
        out.append({"id": a["id"], "title": a["title"], "text": t, "too_long": t is None, "locked_to": a["employer"]})
    return out
