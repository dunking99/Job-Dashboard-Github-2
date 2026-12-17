"""Skill gaps: what the adverts ask for that no CONFIRMED statement covers. Never adds a claim by itself."""
import re

from . import core, fields, statements, textutil

TOOLS = ["python", "sql", "excel", "vba", "r", "stata", "spss", "tableau", "power bi", "powerbi", "matlab", "java", "javascript", "typescript", "c++", "bloomberg", "refinitiv",
         "factset", "sas", "scala", "git", "docker", "aws", "azure", "nvivo", "qualtrics", "jira", "sharepoint", "salesforce", "sap", "latex", "pandas", "machine learning",
         "financial modelling", "data analysis", "statistics", "econometrics", "valuation", "accounting", "project management", "stakeholder management", "public speaking",
         "report writing", "policy analysis", "research methods", "quantitative", "qualitative", "presentation", "negotiation", "french", "german", "spanish", "mandarin"]
QUALS = [r"\b2[:.]1\b", r"\bfirst[- ]class\b", r"\bmaster'?s\b", r"\bmsc\b", r"\bphd\b", r"\bacca\b", r"\baca\b", r"\bcfa\b", r"\bcima\b", r"\bchartered\b", r"\bsc clearance\b",
         r"\bsecurity clearance\b", r"\bdriving licence\b", r"\bdriving license\b", r"\bcss\b"]
NICE = re.compile(r"\b(desirable|nice to have|bonus|preferred|advantageous|ideally|an advantage|a plus|beneficial)\b", re.I)
REQ = re.compile(r"\b(essential|must|required|requirement|need to|should have|you will have|you have|minimum)\b", re.I)
NEG = re.compile(r"(no (prior |previous |relevant |formal )?(\w+ )?experience (is )?(needed|required|necessary)|not required|not essential|not necessary|no need for|don'?t need|do not need|without (any )?experience|no .{0,30} required)", re.I)
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d+\s*)?years?'?\s*(?:of\s+)?(?:relevant\s+|proven\s+|previous\s+|work\s+)?(?:experience|working)", re.I)
EXP_IN = re.compile(r"experience\s+(?:in|with|of|using)\s+([a-z][a-z0-9 +#&/-]{2,40}?)(?:[.,;:)]|\band\b| or |$)", re.I)


def _term_rx(t):
    return re.compile(r"(?<![a-z0-9+#])" + re.escape(t) + r"(?![a-z0-9+#])", re.I)


TOOL_RX = [(t, _term_rx(t)) for t in TOOLS]


def extract_asks(advert):
    """[{term, kind, level ('required'|'nice'), }] - negated sentences ('no experience needed') are skipped."""
    text = textutil.to_text(advert or "")
    out, seen = [], set()
    for sent in re.split(r"(?<=[.!?;])\s+|\n+", text):
        if not sent.strip() or NEG.search(sent):
            continue
        level = "nice" if NICE.search(sent) else "required"
        found = []
        for t, rx in TOOL_RX:
            if rx.search(sent):
                found.append((t.replace("powerbi", "power bi"), "skill or tool"))
        for q in QUALS:
            m = re.search(q, sent, re.I)
            if m:
                found.append((m.group(0).lower(), "qualification"))
        for m in YEARS.finditer(sent):
            found.append((f"{m.group(1)}+ years of experience", "years"))
        for m in EXP_IN.finditer(sent):
            term = m.group(1).strip().lower()
            if 2 < len(term) < 40 and term.split()[0] not in textutil.STOP and not any(f[0] == term for f in found):
                found.append((term, "experience"))
        for term, kind in found:
            k = (term, level)
            if k not in seen:
                seen.add(k)
                out.append({"term": term, "kind": kind, "level": level})
    # a term asked for as required anywhere beats a nice-to-have mention
    req = {a["term"] for a in out if a["level"] == "required"}
    return [a for a in out if not (a["level"] == "nice" and a["term"] in req)]


def covered_by(term, sts=None):
    """ids of confirmed statements that mention the term (whole words / phrase)."""
    sts = sts if sts is not None else statements.confirmed()
    t = term.lower()
    if t.endswith("years of experience"):
        return []                                           # years can only be shown by dates; never auto-covered
    rx = _term_rx(t.replace("power bi", "power ?bi"))
    rx = re.compile(rx.pattern.replace(r"power\ bi", "power ?bi"), re.I)
    out = []
    for d in sts:
        blob = " ".join([d["text"], d.get("short", ""), d.get("long", "")] + d["tags"])
        if _term_rx(t).search(blob) or (t == "power bi" and re.search(r"power ?bi", blob, re.I)):
            out.append(d["id"])
    return out


def for_job(advert):
    sts = statements.confirmed()
    return [dict(a, covered=covered_by(a["term"], sts)) for a in extract_asks(advert)]


def decisions():
    c = core.connect()
    try:
        return {r["term"]: dict(r) for r in c.execute("SELECT * FROM gap_decisions")}
    finally:
        c.close()


def decide(term, decision, statement_id=""):
    if decision not in ("have", "dont", "not_relevant", "clear"):
        raise ValueError("bad decision")
    c = core.connect()
    try:
        if decision == "clear":
            c.execute("DELETE FROM gap_decisions WHERE term=?", (term,))
        else:
            c.execute("INSERT OR REPLACE INTO gap_decisions VALUES(?,?,?,?)", (term, decision, statement_id, core.now()))
        c.commit()
    finally:
        c.close()


def have_this(term, my_sentence, section="", item_id=""):
    """'I have this': you write ONE sentence about it, in your words. It starts UNCONFIRMED. Nothing is claimed until you confirm it."""
    sid = statements.from_answers({"what": my_sentence}, item_id=item_id, section=section)
    decide(term, "have", sid)
    return sid


def over_jobs(jobs):
    """jobs: iterable of (key, title, advert_text). -> {field: [ {term, kind, count, examples:[(key,title)], level_counts} ]} for terms NO confirmed
    statement covers and the person has not ruled out. Most-asked first."""
    sts = statements.confirmed()
    dec = decisions()
    by_field = {}
    for key, title, advert in jobs:
        if len(textutil.to_text(advert or "")) < 300:
            continue
        fld = fields.classify(title, advert)["field"]
        for a in extract_asks(advert):
            if covered_by(a["term"], sts) or dec.get(a["term"], {}).get("decision") in ("not_relevant",):
                continue
            o = by_field.setdefault(fld, {}).setdefault(a["term"], {"term": a["term"], "kind": a["kind"], "count": 0, "required": 0, "examples": [],
                                                                    "decision": dec.get(a["term"], {}).get("decision", "")})
            o["count"] += 1
            o["required"] += a["level"] == "required"
            if len(o["examples"]) < 3:
                o["examples"].append((key, title))
    return {f: sorted(v.values(), key=lambda x: (-x["count"], x["term"])) for f, v in by_field.items()}
