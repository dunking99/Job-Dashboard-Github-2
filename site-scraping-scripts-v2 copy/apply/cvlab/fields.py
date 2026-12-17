"""What kind of job is this? Seven answers for CV purposes (not the scorer's): decided from the TITLE, from the advert only when the
title says nothing. Returns the word that decided it. 'unsure' is a normal answer."""
import re

from . import core, textutil

# stems are written as regex pieces; matched on word starts, case-insensitive
TERMS = {
    "consulting": [r"consult\w*", r"advisory", r"management consult\w*", r"strategy (analyst|associate|consult\w*)", r"transformation"],
    "security": [r"cyber\w*", r"infosec", r"information security", r"security (analyst|officer|engineer|operations|architect|specialist|advis\w+|manager|clearance|vetting|researcher)",
                 r"intelligence", r"counter.?terror\w*", r"national security", r"threat\w*", r"geopolitical", r"political risk", r"resilience",
                 r"defen[cs]e", r"penetration test\w*", r"soc analyst", r"vulnerabilit\w+", r"protective", r"safeguarding"],
    "policy": [r"polic(y|ies)", r"politic\w*", r"parliament\w*", r"public affairs", r"government affairs", r"civil service", r"fast stream", r"legislat\w*",
               r"councillor", r"caseworker", r"ministerial", r"diplomat\w*", r"think.?tank", r"advocacy", r"lobby\w*", r"campaign\w*", r"public sector",
               r"\bmp\b", r"public relations", r"communications? (officer|assistant|executive)", r"foreign", r"international relations", r"regulat(ory|ion) affairs",
               r"economist", r"economic\w*", r"government", r"stakeholder", r"policy"],
    "technology": [r"software", r"developer", r"data (scien\w+|engineer\w*|analy\w+|analytics)", r"machine learning", r"\bai\b", r"artificial intelligence",
                   r"python", r"devops", r"cloud", r"full.?stack", r"front.?end", r"back.?end", r"web (developer|designer)", r"\bit (support|analyst|graduate|technician)\b",
                   r"technolog\w*", r"digital", r"product (manager|analyst|owner)", r"\bux\b", r"engineer\w*", r"programmer", r"\bsre\b", r"\bqa\b", r"tester",
                   r"database", r"\bsql\b", r"analytics", r"\bbi\b", r"automation", r"\bapi\b", r"mobile", r"\bios\b", r"android", r"\bdata\b", r"systems?"],
    "finance": [r"financ\w+", r"bank\w*", r"invest\w+", r"audit\w*", r"account(ant|ants|ing|s)\b", r"accountancy", r"\btax\w*", r"treasury", r"trader", r"trading", r"markets?\b",
                r"equity", r"equities", r"fixed income", r"credit", r"asset management", r"wealth", r"actuar\w+", r"insurance", r"underwrit\w+", r"private equity",
                r"venture capital", r"m&a", r"corporate finance", r"quant\w*", r"\bfunds?\b", r"payments?", r"fintech", r"\brisk\b", r"compliance", r"\baml\b", r"\bkyc\b",
                r"pension\w*", r"reinsurance", r"broker\w*", r"capital", r"fp&a", r"controller", r"loan\w*", r"mortgage\w*", r"lending", r"derivatives?", r"hedge",
                r"portfolio", r"economics? (analyst)", r"ledger", r"payroll", r"bookkeep\w+", r"billing", r"procurement"],
    "research": [r"research\w*", r"insight\w*", r"evaluation", r"evidence", r"statistician", r"scientist", r"survey", r"social research", r"analysis", r"analyst"],
}
WEAK = {"research"}
OTHER = [r"nurs\w+", r"teach\w*", r"driver", r"chef", r"cook", r"cleaner", r"retail", r"warehouse", r"care (assistant|worker)", r"electrician", r"plumber",
         r"carpenter", r"barista", r"waiter", r"waitress", r"receptionist", r"mechanic", r"labourer", r"security guard", r"midwife", r"paramedic",
         r"pharmacist", r"dentist", r"veterinary", r"sales (assistant|advisor|executive)", r"store", r"hairdress\w+", r"beautician", r"fitness", r"lecturer", r"surgeon"]


def _rx(terms):
    return re.compile(r"(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])" % "|".join(terms), re.I)


RX = {f: _rx(t) for f, t in TERMS.items()}
OTHER_RX = _rx(OTHER)
SPLIT = re.compile(r"\s+[-–—|]\s+|\s*[,(:/]\s*|\s+at\s+|\s+for\s+")


def _matches(part):
    out = []
    for f, rx in RX.items():
        for m in rx.finditer(part):
            out.append((m.start(), f, m.group(0)))
    return sorted(out)


def _pick(ms):
    strong = [m for m in ms if m[1] not in WEAK]
    if strong:
        cons = [m for m in strong if m[1] == "consulting"]
        return (cons or strong)[0]
    return ms[0] if ms else None


def from_title(title):
    """(field, word) or None"""
    title = textutil.to_text(title or "")
    if not title or title == core.UNK:
        return None
    parts = SPLIT.split(title, maxsplit=1)
    head, tail = parts[0], (parts[1] if len(parts) > 1 else "")
    hm, tm = _matches(head), _matches(tail)
    h, t = _pick(hm), _pick(tm)
    if h and h[1] not in WEAK:
        return h[1], h[2]
    if t and t[1] not in WEAK:
        return t[1], t[2]
    if h:
        return h[1], h[2]
    if t:
        return t[1], t[2]
    if OTHER_RX.search(title):
        m = OTHER_RX.search(title)
        return "other", m.group(0)
    return None


def from_text(text, limit=3000):
    """Only used when the title says nothing: needs 3 hits for a field and twice the next field. (field, word) or None"""
    text = textutil.to_text(text or "")[:limit]
    if len(text) < 200:
        return None
    counts, first = {}, {}
    for f, rx in RX.items():
        if f in WEAK:
            continue
        found = [m.group(0).lower() for m in rx.finditer(text)]
        if found:
            counts[f] = len(found)
            first[f] = max(set(found), key=found.count)
    if not counts:
        return None
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])
    top = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0
    if top[1] >= 3 and top[1] >= 2 * second:
        return top[0], first[top[0]]
    return None


def classify(title, advert_text=""):
    """{'field', 'word', 'from': 'title'|'advert'|'none'}"""
    r = from_title(title)
    if r:
        return {"field": r[0], "word": r[1], "from": "title"}
    r = from_text(advert_text)
    if r:
        return {"field": r[0], "word": r[1], "from": "advert"}
    return {"field": "unsure", "word": "", "from": "none"}


def decide(key, title, advert_text=""):
    """The user's own choice for this job if there is one, else the automatic answer. Never overwrites a choice."""
    c = core.connect()
    try:
        r = c.execute("SELECT field, by, word FROM job_field WHERE key=?", (key,)).fetchone()
    finally:
        c.close()
    if r and r["by"] == "user":
        return {"field": r["field"], "word": "", "from": "you"}
    return classify(title, advert_text)


def set_user_field(key, field):
    from .settings import FIELDS
    if field not in FIELDS + ["unsure"]:
        raise ValueError("unknown field")
    c = core.connect()
    try:
        c.execute("INSERT OR REPLACE INTO job_field VALUES(?,?,?,?,?)", (key, field, "user", "", core.now()))
        c.commit()
    finally:
        c.close()


def clear_user_field(key):
    c = core.connect()
    try:
        c.execute("DELETE FROM job_field WHERE key=? AND by='user'", (key,))
        c.commit()
    finally:
        c.close()


def tags_for_text(text):
    """Job-field tags for a piece of CV text: the fields whose terms appear most (a field with far fewer hits than the best one is left out).
    The user can edit them."""
    counts = {f: len(rx.findall(text or "")) for f, rx in RX.items()}
    best = max(counts.values() or [0])
    if best == 0:
        return []
    return sorted(f for f, n in counts.items() if n >= max(1, 0.6 * best))
