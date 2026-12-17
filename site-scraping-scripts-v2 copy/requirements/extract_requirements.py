"""Requirements card for a job: the same short fields for every job. Rules only, no AI.

  python -X utf8 extract_requirements.py                  first 5 rated jobs
  python -X utf8 extract_requirements.py --range 6-10     rated jobs 6 to 10
  python -X utf8 extract_requirements.py --first N | --last N | --random N | --all
  python -X utf8 extract_requirements.py --rating love    (or okay / no)
  python -X utf8 extract_requirements.py 498578 501666    chosen Bright Network ids

Read-only: touches no database. A field with nothing found shows "-" (never a guess).
"""
import re, sqlite3, sys, textwrap, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "finder"))
import server  # loads the job list (read-only)

USER_DB = HERE.parent.parent / "user_data" / "user.sqlite"

# ---------------------------------------------------------------- finding the requirements part
START = re.compile(r"^(entry )?(requirements?|what (we.?re|we are) looking for|what (you.?ll|you will) bring|you.?ll bring|"
                   r"what you (need|.?ll need)( to apply)?|your skills.*|skills (&|and) (experience|talents)|"
                   r"(basic|minimum|essential|required|preferred|desirable) qualifications|qualifications|"
                   r"who we.?re looking for|about you|the successful candidate.*|what we.?d like to see|essential criteria|"
                   r"who you are|are you .*|eligibility)\s*:?$", re.I)
END = re.compile(r"^(what we.?ll offer|what we offer|what.?s in it|you.?ll benefit|benefits|why |who we are|about (us|the)|"
                 r"what happens|how to apply|ready to|information at|uniting|selection process|our (inclusive|process)|"
                 r"equal opportunit|diversity|the duties|what you.?ll be doing|key job responsib|a day in the life|"
                 r"your objectives|responsibilities|the role|opportunities|support:|learning sessions)", re.I)


HEAD_WORDS = re.compile(r"need|looking for|require|qualif|you.?ll bring|you will bring|bring to|criteria|eligib|who you are|about you|"
                        r"skills and|skills,|skills &|education|essential|desirable|what we want|hear from you", re.I)
HEAD_NOT = re.compile(r"responsib|offer|do you want|will do|will get|will learn|be doing|will be|help|benefit|how can|why|about (us|the)|who we are|"
                      r"contact|method", re.I)


def is_start(l):
    l = l.strip().rstrip("?:").strip()
    if START.match(l):
        return True
    return len(l) <= 60 and bool(HEAD_WORDS.search(l)) and not HEAD_NOT.search(l) and not re.search(r"[a-z]{3,} [a-z]{3,} [a-z]{3,} [a-z]{3,} [a-z]{3,} [a-z]{3,}", l)


def req_text(desc):
    """Text under the requirement headings only (empty string if none found)."""
    out, mode = [], False
    for l in (x.strip() for x in desc.replace("\r", "").split("\n")):
        if not l:
            continue
        short = len(l) <= 70 and not l.endswith(".")
        if short and is_start(l):
            mode = True
            continue
        if mode and short and END.match(l):
            mode = False
            continue
        if mode:
            out.append(l)
    return "\n".join(out)


def sentences(text):
    for chunk in text.split("\n"):
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", chunk.strip()):
            if s.strip():
                yield s.strip()


# ---------------------------------------------------------------- small helpers
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
MNUM = {m.lower(): i for i, m in enumerate(MONTHS.split("|"), 1)}
NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
DATE = (r"(?:(\d{1,2})(?:st|nd|rd|th)?\s+(" + MONTHS + r")(?:\s+(20\d\d))?|(" + MONTHS +
        r")\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(20\d\d))?|(\d{1,2})/(\d{1,2})/(20\d\d))")


def fmt_date(m, default_year=None):
    g = m.groups()
    if g[0]:
        d, mo, y = int(g[0]), MNUM[g[1].lower()], g[2]
    elif g[3]:
        d, mo, y = int(g[4]), MNUM[g[3].lower()], g[5]
    else:
        d, mo, y = int(g[6]), int(g[7]), g[8]
    y = y or default_year
    return f"{d:02d}/{mo:02d}/{y}" if y else f"{d:02d}/{mo:02d} (year not stated)"


def short(s, n=110):
    s = re.sub(r"\s+", " ", s).strip(" ,;:.")
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def uniq(seq):
    seen, out = set(), []
    for x in seq:
        if x.lower() not in seen:
            seen.add(x.lower()); out.append(x)
    return out


# ---------------------------------------------------------------- the fields
def f_study(t):
    bits = []
    if re.search(r"penultimate", t, re.I): bits.append("Penultimate year")
    if re.search(r"final[- ]year", t, re.I): bits.append("Final year")
    if re.search(r"currently (enrolled|studying|pursuing|undertaking)|pursuing a|in the process of obtaining|studying (for|towards)", t, re.I):
        bits.append("Currently studying")
    if re.search(r"(expect(ed)? to (graduate|achieve)|on track to graduate|anticipated graduation)", t, re.I):
        bits.append("Graduating soon")
    lv = []
    if re.search(r"\bbachelor|undergraduate", t, re.I): lv.append("Bachelor's")
    if re.search(r"\bmaster|postgraduate", t, re.I): lv.append("Master's")
    if re.search(r"\bphd|doctorate", t, re.I): lv.append("PhD")
    if lv: bits.append(" or ".join(lv))
    elif re.search(r"\bdegree\b", t, re.I): bits.append("Degree")
    return "; ".join(uniq(bits))


def f_other_quals(t):
    out = []
    m = re.search(r"(\d+)\s+UCAS points", t, re.I)
    if m: out.append(m.group(1) + " UCAS points")
    m = re.search(r"(\d+|five|four|three)\s+GCSEs?[^.]{0,60}", t, re.I)
    if m: out.append(short(m.group(0), 80))
    elif re.search(r"\bGCSEs?\b", t): out.append("GCSEs")
    if re.search(r"\bA[- ]levels?\b", t) and not any("UCAS" in x for x in out): out.append("A-levels")
    if re.search(r"\bPGCE\b", t) and re.search(r"(hold|have|require|need)[^.]{0,30}PGCE", t, re.I): out.append("PGCE")
    return "; ".join(out)


def f_age(t):
    m = re.search(r"aged (\d\d)(?: to |-|–)(\d\d)", t, re.I) or re.search(r"(?:minimum age of|must be (?:at least )?|over the age of) ?(\d\d)(?:\s+(?:years|or over|or older))", t, re.I)
    return (f"{m.group(1)}-{m.group(2)}" if m and m.lastindex == 2 else f"{m.group(1)}+") if m else ""


STUDENT_RX = re.compile(r"penultimate|final[- ]year|currently (enrolled|studying|pursuing|undertaking)|must be (a |an )?(current )?(student|enrolled)|"
                        r"enrolled (at|in|on) (a )?(university|degree|an? )|(pursuing|studying for) (a |an )?(bachelor|master|degree|undergraduate)|"
                        r"in (the )?(final|penultimate|second|third) year|returning to (university|your studies)|undergraduate student", re.I)
GRAD_RX = re.compile(r"\b(hold|holds|has|have)\b[^.]{0,20}\bor\b[^.]{0,30}\b(expect|in the process|obtain|achiev)|degree,? or (be )?expected|recent graduate|recently graduated|have (already )?graduated|already graduated|graduated (within|in the last|in the past|before|from)|"
                     r"graduates? (are )?(welcome|eligible|encouraged)|\bor (a )?(recent )?graduate\b|hold(ing)? (a|an|or) .{0,40}degree|"
                     r"(have|achieved|obtained|completed|awarded) (a |an )?(.{0,25})degree|degree (already )?(achieved|obtained|completed)|"
                     r"no more than \d+ (years?|months?) (since|after) graduat|within \d+ (years?|months?) of graduat", re.I)


def f_who(t):
    st, gr = bool(STUDENT_RX.search(t)), bool(GRAD_RX.search(t))
    if st and gr: return "Students and graduates (check wording)"
    if st: return "STUDENTS ONLY"
    if gr: return "Graduates welcome"
    return "Unclear"



def f_grad_year(t):
    ys = []
    for s in sentences(t):
        if re.search(r"graduat", s, re.I):
            ys += re.findall(r"20\d\d", s)
    return " or ".join(uniq(ys))


def f_grade(t):
    if re.search(r"2[:.]1", t): g = "2:1 or above"
    elif re.search(r"2[:.]2", t): g = "2:2 or above"
    elif re.search(r"first[- ]class|\b1st\b", t, re.I): g = "First"
    else: g = ""
    if re.search(r"do not require a (set|specific|minimum)|no (set |specific )?(minimum )?(degree )?(grade|classification)", t, re.I):
        g = "No minimum required"
    return g


def f_subjects(t):
    m = re.search(r"(?:degree|bachelor.?s|master.?s|studying|pursuing)[^.;:]{0,60}?\b(?:in|of)\s+([A-Z][^.;(]{3,200})", t)
    if not m:
        return ""
    s = re.split(r"\s+(?:or|and)?\s*(?:a )?(?:closely )?related|\bpreferred\b|,? or be\b|\bwith\b", m.group(1))[0]
    if re.search(r"related", m.group(1), re.I):
        s = s.rstrip(" ,") + " (or related)"
    return short(s, 120)


def f_experience(t):
    for s in sentences(t):
        if re.match(r"(gain|develop|build|you.?ll|learn|support|assist|that experience)", s, re.I) or re.search(r"could come from|potential matters", s, re.I):
            continue
        if re.search(r"you will|you.?ll|we are|we.?re|access to|whether|gain |be involved|passionate|enrol+ment|learning and|opportunity|looking for|extracurricular|undertaken", s, re.I):
            continue
        if re.search(r"\bexperience\b", s, re.I) and re.search(r"(previous|prior|relevant|proven|demonstrat|work|industry|internship|placement|years?|desirable|essential|not necessary|not essential|knowledge)", s, re.I):
            tag = "Not essential: " if re.search(r"not (essential|necessary|required)|desirable|preferred|helpful", s, re.I) else ""
            s2 = re.sub(r"\s*(is|are) (desirable|preferred|helpful)[^.]*|,? but (it )?(is |isn.?t )?not (essential|necessary)\.?", "", s, flags=re.I)
            return short(tag + s2, 110)
    return ""


SKILLS = [("Communication", r"communicat"), ("Analytical", r"analytical|analysis"), ("Problem-solving", r"problem[- ]solving"),
          ("Teamwork", r"team ?work|team player|collaborat"), ("Attention to detail", r"attention to detail"),
          ("Leadership", r"leadership"), ("Organisation / time management", r"organi[sz]|time management"),
          ("Initiative", r"initiative|proactive|self[- ]starter"), ("Numeracy", r"numerate|numeracy|quantitative"),
          ("Adaptability", r"adaptab|flexib"), ("Negotiation", r"negotiat"), ("Creativity", r"creativ")]


def f_skills(t):
    return ", ".join(n for n, rx in SKILLS if re.search(rx, t, re.I))


def f_technical(t):
    m = re.search(r"((?:sound |strong |good )?(?:knowledge|understanding)[^.]{0,60}technical skills[^.]{0,40})", t, re.I)
    return short(m.group(1), 100) if m else ""


TOOLS = ["Excel", "VBA", "Python", "SQL", "R", "Power BI", "Tableau", "Bloomberg", "MS Office", "PowerPoint", "Java", "C++", "SAS", "Stata", "MATLAB", "AutoCAD", "SAP"]


def f_tools(t):
    out = []
    for n in TOOLS:
        rx = r"\bMicrosoft Office\b|\bMS Office\b" if n == "MS Office" else r"(?<![\w+])" + re.escape(n) + r"(?![\w+])"
        if (n == "R" and not re.search(r"\bR\b(?= programming| language|,| and)", t)):
            continue
        if re.search(rx, t, re.I if n != "R" else 0):
            out.append(n)
    return ", ".join(out)


def f_languages(t):
    out = []
    for m in re.finditer(r"(fluen\w+|native|proficien\w+)[^.]{0,40}?\b(English|French|German|Spanish|Italian|Mandarin|Arabic|Portuguese|Dutch)\b(?:[^.]{0,20}?\b(C1|C2|B2)\b)?", t, re.I):
        out.append(m.group(2) + (f" ({m.group(3).upper()})" if m.group(3) else ""))
    for m in re.finditer(r"\b(English|French|German|Spanish|Italian|Mandarin|Arabic)\b[^.]{0,30}?\b(C1|C2)\b", t):
        out.append(f"{m.group(1)} ({m.group(2)})")
    return ", ".join(uniq(out))


def f_rtw(t):
    nospon = re.search(r"(unable|cannot|can.?t|not able|do not|don.?t|will not|not) (to )?(provide |offer |able to )?(sponsor|visa)|no (visa )?sponsorship|not require (visa )?sponsorship|must not require", t, re.I)
    rtw = re.search(r"right to work|eligible to work|work in the UK|legally entitled", t, re.I)
    if nospon and rtw: return "UK right to work needed; no visa sponsorship"
    if nospon: return "No visa sponsorship"
    if rtw: return "UK right to work needed"
    return ""


def f_licence(t):
    m = re.search(r"((?:full )?(?:UK )?driving licen[cs]e)", t, re.I)
    return "Driving licence needed" if m else ""


def f_travel(t):
    bits = []
    if re.search(r"willing(ness)? to (travel|relocate)|geographically mobile|must be mobile", t, re.I): bits.append("Travel / mobility")
    m = re.search(r"relocate (internationally )?for (?:a |an )?([\w-]+[- ]month)", t, re.I)
    if m: bits.append("Relocate for " + m.group(2).replace("-", " ") + "s")
    return "; ".join(bits)


def f_location(t, j):
    m = re.search(r"(?:role|position|job|internship|programme|scheme)s? (?:is|are) based (?:in|at) ([^.]+)", t, re.I) or \
        re.search(r"\bbased (?:in|at) ((?:[A-Z][\w&'-]+(?:,| and| or)? ?){1,8})", t)
    loc = ""
    if m:
        loc = re.sub(r"\s+", " ", m.group(1)).strip(" ,.")
        loc = re.split(r"\.\s|\bAll\b|\bwith\b|,? where\b", loc)[0].strip(" ,.")
        loc = loc.replace(" and ", ", ")
    db = re.sub(r"\s*\|\s*\+\d+ more", "", (j.get("location") or "").replace("_unknown_", "")).strip()
    return short(loc, 100) if loc else short(db, 100)


def f_office(t):
    m = re.search(r"(?:minimum of |at least |min(?:imum)? )?(\d|one|two|three|four|five)\s+days?\s+(?:each|a|per)\s+week[^.]{0,40}(?:office|on[- ]site|in person)", t, re.I) or \
        re.search(r"(?:office|on[- ]site|in person)[^.]{0,40}?(\d|one|two|three|four|five)\s+days?\s+(?:each|a|per)\s+week", t, re.I)
    if m:
        n = m.group(1).lower(); n = NUMW.get(n, n)
        return f"{n} days/week in office" + (" (minimum)" if re.search(r"minimum|at least", m.group(0), re.I) else "")
    if re.search(r"\bhybrid\b", t, re.I): return "Hybrid"
    if re.search(r"fully remote|100% remote", t, re.I): return "Remote"
    if re.search(r"(?:wfh|work from home|remote working)[^.]{0,40}?(\d) days", t, re.I):
        return "Up to " + re.search(r"(\d) days", t).group(1) + " days/week from home"
    return ""


def f_duration(t):
    for s in sentences(t):
        if re.search(r"intern|placement|programme|scheme|duration|ideally|fixed|rotation|assignment|\bweek\b", s, re.I):
            m = re.search(r"(\d+(?:\s*(?:to|-|–)\s*\d+)?|one|two|three|six|twelve)[- ](week|month|year)s?\b(?![- ]old)", s, re.I)
            if m:
                return f"{m.group(1)} {m.group(2).lower()}s"
    return ""


def f_start(t):
    m = re.search(r"(?:start(?:ing|s)?|commence\w*|begin\w*|join\w*)[^.]{0,50}?\b(" + MONTHS + r")(?:\s+(20\d\d))?(?:\s+or\s+(" + MONTHS + r"))?", t, re.I) or \
        re.search(r"\b(" + MONTHS + r")(?:\s+(20\d\d))?\s+(?:start|intake)", t, re.I)
    if not m:
        return ""
    g = m.groups()
    return " or ".join(x for x in [g[0] + (" " + g[1] if g[1] else ""), g[2] if len(g) > 2 and g[2] else None] if x)


def f_dates(t, j):
    op = cl = ""
    m = re.search(r"\bopen(?:s|ing|ed)?\s*(?:on |from |:\s*)?" + DATE, t, re.I)
    if m:
        op = fmt_date(m)
    year = op[-4:] if op[-4:].isdigit() else None
    m = re.search(r"\b(?:clos(?:e|es|ing)|deadline|open until)\b[^.]{0,30}?(?:on |is |date:? )?" + DATE, t, re.I)
    if m:
        cl = fmt_date(m, year)
    if not cl:
        c = (j.get("closing_date") or "").replace("_unknown_", "")
        if re.match(r"\d{4}-\d\d-\d\d", c):
            cl = c[8:10] + "/" + c[5:7] + "/" + c[:4]
    if not cl and re.search(r"rolling|ongoing basis|first come|as soon as possible|close early", t, re.I):
        cl = "Rolling / may close early"
    return op, cl


def f_application(t):
    bits = []
    if re.search(r"\bPDF\b", t): bits.append("CV as PDF")
    if re.search(r"CV must include[^.]*grade|include[^.]*grade", t, re.I): bits.append("grade on CV")
    if re.search(r"cover letter", t, re.I): bits.append("cover letter")
    if re.search(r"video interview", t, re.I): bits.append("video interview")
    if re.search(r"assessment cent(re|er)", t, re.I): bits.append("assessment centre")
    return ", ".join(bits)


def card(j):
    full = j["description"]
    rq = req_text(full)
    scope = rq if rq else full          # study / experience / skills: requirements part if found
    op, cl = f_dates(full, j)
    return [
        ("Who can apply", f_who(scope)),
        ("Study status / degree", f_study(scope)),
        ("Graduation year", f_grad_year(scope)),
        ("Minimum grade", f_grade(scope)),
        ("Other qualifications", f_other_quals(scope)),
        ("Age", f_age(full)),
        ("Subjects", f_subjects(scope)),
        ("Experience", f_experience(scope)),
        ("Skills asked for", f_skills(scope)),
        ("Technical", f_technical(full)),
        ("Software / tools", f_tools(scope)),
        ("Languages", f_languages(scope)),
        ("Right to work", f_rtw(full)),
        ("Driving licence", f_licence(full)),
        ("Travel / relocation", f_travel(full)),
        ("Location", f_location(full, j)),
        ("Office days", f_office(full)),
        ("Duration", f_duration(full)),
        ("Start", f_start(full)),
        ("Opening date", op),
        ("Closing date", cl),
        ("Application", f_application(full)),
    ], bool(rq)


# ---------------------------------------------------------------- output
def get_rated():
    c = sqlite3.connect(str(USER_DB))
    ids = [r[0] for r in c.execute("select id from ratings")]
    labels = dict(c.execute("select id,label from ratings"))
    import json, urllib.request
    try:      # same order the rating page showed
        d = json.load(urllib.request.urlopen("http://127.0.0.1:7505/api/jobs?rate=1", timeout=5))
        ids = [j["id"] for j in d["jobs"] if j["id"] in labels]
    except Exception:
        pass
    return ids, labels


def show(ids, labels):
    w = min(shutil.get_terminal_size((100, 20)).columns, 110) - 2
    for n, i in enumerate(ids, 1):
        j = server.BY_ID[i]
        rows, found = card(j)
        print()
        print("=" * w)
        print(textwrap.fill(f"{n}. {j['title']}  |  {j['company']}", w, subsequent_indent="   "))
        if i in labels:
            print(f"   You rated it: {labels[i].upper()}")
        print("=" * w)
        if not found:
            print("   (no requirements heading found: study/experience/skills read from the whole page)")
        for label, val in rows:
            print(textwrap.fill(f"{label:<22}: {val or '-'}", w, subsequent_indent=" " * 24))
    print()


def main():
    a = sys.argv[1:]
    all_ids, labels = get_rated()
    n = len(all_ids)
    if not a: ids = all_ids[:5]
    elif a[0] == "--first": ids = all_ids[:int(a[1])]
    elif a[0] == "--last": ids = all_ids[-int(a[1]):]
    elif a[0] == "--range":
        lo, hi = a[1].split("-"); ids = all_ids[int(lo) - 1:int(hi)]
    elif a[0] == "--random":
        import random; ids = random.sample(all_ids, min(int(a[1]), n))
    elif a[0] == "--rating": ids = [i for i in all_ids if labels.get(i) == a[1].lower()]
    elif a[0] == "--all": ids = all_ids
    else: ids = [x if "|" in x else "Bright Network|" + x for x in a]
    print(f"({len(ids)} of {n} rated jobs)")
    show(ids, labels)


if __name__ == "__main__":
    main()
