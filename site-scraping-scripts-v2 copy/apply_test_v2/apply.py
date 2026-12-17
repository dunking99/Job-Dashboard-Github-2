"""Semi-automatic applying: read each job's application questions, collect Alex's answers once, fill the form, STOP before Submit.

  apply.py extract [--bands Strong Possible] [--limit N] [--job SITE:JOB_ID]   read the questions of open, well-scored jobs
  apply.py todo                      write answers_to_write.csv: every question that still needs an answer from Alex
  apply.py import [file]             read Alex's answers back from answers_to_write.csv (blank rows are ignored)
  apply.py status                    which jobs are ready to fill, which still need answers
  apply.py extract --browser         read forms that have no public question list (SmartRecruiters, Pinpoint, Teamtailor...)
                                     in the apply Chrome: page 1 only, nothing is typed or sent
  apply.py fill SITE:JOB_ID [--test] open the job's form in the "apply" Chrome (port 9224), fill it, and stop.
                                     It never clicks Submit: Alex checks the page and presses it himself.
       --continue                    carry on in the tab that is already open (after you filled a page by hand)
       --create-account              allowed to make an account on that site with your details (password -> Keychain)
       --url URL --platform NAME     fill any form link (no job needed; with --test for trying a filler)

Platforms: Greenhouse (in this file, unchanged) + one module per platform in fillers/ (Workday, Oleeo, Oracle,
SmartRecruiters, iCIMS, SuccessFactors, Ashby, Workable, Lever, Pinpoint, Teamtailor, Milkround, Civil Service Jobs...).
The platform comes from portals.sqlite (resolve_portals.py) or the job's own links (platform_of). See FILLERS.md.
Passwords: macOS Keychain only (keychain.py), never in files or logs.

Answers are reused: a profile field (name, email, degree...) comes from applicant.json; a choice question answered once
("Do you require visa sponsorship?") is reused for every job with the same wording; written answers are per company and
question, so "Why QRT?" is never pasted into a Citadel form.
"""
import argparse
import csv
import difflib
import functools
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from dropdowns import same_meaning
import answer_types
import places
import wording_ai

HERE = Path(__file__).parent
ROOT = HERE.parent
DB = Path(os.environ.get("APPLY_DB") or HERE / "apply.sqlite")
TODO = HERE / "answers_to_write.csv"
UA = {"User-Agent": "PersonalJobFinder/1.0"}
CDP = "http://127.0.0.1:9224"
CHROME_PROFILE = HERE / "chrome_profile_apply"          # same folder open_chrome_apply.command uses

sys.path.insert(0, str(ROOT))

# ---------------------------------------------------------------- platforms
PLATFORMS = [("greenhouse", "Greenhouse"), ("grnh.se", "Greenhouse"), ("myworkdayjobs", "Workday"), ("workday", "Workday"),
             ("oraclecloud", "Oracle"), ("taleo", "Oracle"), ("successfactors", "SuccessFactors"), ("sapsf", "SuccessFactors"),
             ("oleeo", "Oleeo"), ("tal.net", "Oleeo"), ("avature", "Avature"), ("lever.co", "Lever"), ("ashbyhq", "Ashby"),
             ("smartrecruiters", "SmartRecruiters"), ("workable", "Workable"), ("icims", "iCIMS"), ("pinpointhq", "Pinpoint"),
             ("civilservicejobs", "Civil Service Jobs"), ("teamtailor", "Teamtailor"),
             ("jobs.nhs.uk", "NHS Jobs"), ("trac.jobs", "Trac"), ("eploy.net", "Eploy"), ("webitrent", "iTrent"),
             ("eu-careers.europa.eu", "EPSO"), ("epso.europa.eu", "EPSO"), ("careers.un.org", "UN Inspira"), ("inspira.un.org", "UN Inspira"),
             ("jobs.scot.nhs.uk", "JobTrain"), ("jobtrain", "JobTrain"), ("jobsgopublic", "Jobs Go Public"),
             ("eightfold", "Eightfold"), ("careers.britishcouncil.org", "Eightfold")]


def platform_of(*urls):
    for u in urls:
        low = (u or "").lower()
        for key, name in PLATFORMS:
            if key in low:
                return name
    return ""


def greenhouse_ids(job_id, *urls):
    """(board slug, job number) from an ATS job id like greenhouse:slug:123 or any Greenhouse link."""
    m = re.match(r"greenhouse:([^:]+):(\d+)$", job_id or "")
    if m:
        return m.group(1), m.group(2)
    for u in urls:
        u = u or ""
        m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([A-Za-z0-9_-]+)/jobs/(\d+)", u)
        if m:
            return m.group(1), m.group(2)
        m = re.search(r"[?&]for=([A-Za-z0-9_-]+).*?[?&]token=(\d+)", u)
        if m:
            return m.group(1), m.group(2)
    return None


# ---------------------------------------------------------------- database
def db():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS jobs(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, platform TEXT, form_url TEXT, title TEXT,
        company TEXT, score INTEGER, band TEXT, deadline TEXT, state TEXT, read_at TEXT);
    CREATE TABLE IF NOT EXISTS questions(key TEXT, pos INTEGER, field TEXT, label TEXT, kind TEXT, required INTEGER,
        options TEXT, word_limit INTEGER, PRIMARY KEY(key, field));
    CREATE TABLE IF NOT EXISTS answers(scope TEXT, qtext TEXT, answer TEXT, saved_at TEXT, PRIMARY KEY(scope, qtext));
    CREATE TABLE IF NOT EXISTS fact_links(qtext TEXT PRIMARY KEY, fact_key TEXT, label TEXT, saved_at TEXT);
    CREATE TABLE IF NOT EXISTS fills(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, run_at TEXT, page INTEGER,
        field TEXT, question TEXT, value TEXT, source TEXT, required INTEGER, why_blank TEXT);
    CREATE TABLE IF NOT EXISTS fill_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, run_at TEXT, status TEXT,
        reason TEXT, page INTEGER, cv_file TEXT, cv_pages INTEGER, letter_action TEXT, filled_count INTEGER, left_count INTEGER, screenshot TEXT);
    """)
    return c


def record_fill_box(c, key, run_at, page, field, question, value, source, required, why_blank=""):
    """Record one box filled (or left blank) during a run."""
    c.execute(
        "INSERT INTO fills(key, run_at, page, field, question, value, source, required, why_blank) VALUES(?,?,?,?,?,?,?,?,?)",
        (key, run_at, page, field or "", question or "", value or "", source or "blank", int(bool(required)), why_blank or "")
    )
    c.commit()


def record_fill_run(c, key, run_at, status, reason, page, cv_file, cv_pages, letter_action, filled_count, left_count, screenshot=""):
    """Record run-level metadata and outcome for a fill (upsert by key and run_at)."""
    existing = c.execute("SELECT id FROM fill_runs WHERE key=? AND run_at=?", (key, run_at)).fetchone()
    if existing:
        c.execute(
            "UPDATE fill_runs SET status=?, reason=?, page=?, cv_file=?, cv_pages=?, letter_action=?, filled_count=?, left_count=?, screenshot=? "
            "WHERE id=?",
            (status, reason, page, cv_file or "", int(cv_pages or 1), letter_action or "", int(filled_count or 0), int(left_count or 0), screenshot or "", existing[0])
        )
    else:
        c.execute(
            "INSERT INTO fill_runs(key, run_at, status, reason, page, cv_file, cv_pages, letter_action, filled_count, left_count, screenshot) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (key, run_at, status, reason, page, cv_file or "", int(cv_pages or 1), letter_action or "", int(filled_count or 0), int(left_count or 0), screenshot or "")
        )
    c.commit()


def get_fill_runs(c, key):
    return c.execute(
        "SELECT run_at, status, reason, page, cv_file, cv_pages, letter_action, filled_count, left_count, screenshot "
        "FROM fill_runs WHERE key=? ORDER BY run_at DESC", (key,)
    ).fetchall()


def get_fill_boxes(c, key, run_at):
    return c.execute(
        "SELECT page, field, question, value, source, required, why_blank "
        "FROM fills WHERE key=? AND run_at=? ORDER BY page, id", (key, run_at)
    ).fetchall()


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def word_limit(label):
    m = re.search(r"(\d{2,4})\s*(?:words|word limit|-word)", label or "", re.I) or re.search(r"(?:max(?:imum)?|limit|up to)\D{0,15}(\d{2,4})\s*words", label or "", re.I)
    return int(m.group(1)) if m else None


def clean_txt(s):
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).lower().strip()


def is_declaration_or_signature(label):
    low = clean_txt(label)
    if re.search(r"e-?signature|^signature\b|sign your name|electronic signature", low):
        return True
    if re.search(r"\b(?:i\s+certify|i\s+declare|declaration|i\s+hereby\s+declare|i\s+confirm\s+that\s+the\s+information|information\s+(?:supplied|provided)\s+is\s+(?:true|accurate|correct))\b", low):
        return True
    if re.search(r"\b(?:i\s+acknowledge\s+that\s+by\s+submitting|by\s+submitting\s+(?:my|this|your)\s+application|i\s+agree\s+that\s+by\s+submitting)\b", low):
        return True
    if re.search(r"\b(?:pre[- ]employment\s+checks?|pecs?\b|background\s+checks?)\b", low):
        return True
    if re.search(r"\ballow\s+us\s+to\s+process\s+your\s+personal\s+information\b", low):
        return True
    if re.search(r"\bconsent\s+to\s+(?:processing|background|checks)\b", low):
        return True
    return False


def is_employer_specific(label):
    low = clean_txt(label)
    if re.search(r"\b(?:why\s+(?:do\s+you\s+want\s+to\s+)?(?:work|join)|why\s+us\b|why\s+this\s+(?:role|company|firm|position)|why\s+are\s+you\s+interested\s+in\s+(?:us|this\s+role|working\s+(?:for|at)\s+us))\b", low):
        return True
    if re.search(r"\b(?:what\s+(?:attracts\s+you\s+to|interests\s+you\s+about|do\s+you\s+know\s+about)\s+(?:us|this\s+(?:company|firm|role)))\b", low):
        return True
    if re.search(r"\b(?:cover\s+letter|statement\s+of\s+interest)\b", low):
        return True
    return False


# ---------------------------------------------------------------- profile fields & facts (applicant.json)
FACT_DEFINITIONS = answer_types.NAMES


def get_fact_link(c, label):
    if not c or not label:
        return None
    try:
        r = c.execute("select fact_key from fact_links where qtext=?", (norm(label),)).fetchone()
        return r[0] if r else None
    except Exception:
        return None


def set_fact_link(c, label, fact_key):
    if not c or not label or not fact_key:
        return
    c.execute("insert or replace into fact_links values(?,?,?,?)",
              (norm(label), fact_key, label.strip(), datetime.now().isoformat(timespec="seconds")))
    c.commit()


def delete_fact_link(c, label):
    if not c or not label:
        return
    c.execute("delete from fact_links where qtext=?", (norm(label),))
    c.commit()


def all_fact_links(c):
    if not c:
        return []
    try:
        return c.execute("select qtext, fact_key, label, saved_at from fact_links order by saved_at desc").fetchall()
    except Exception:
        return []


STOP_WORDS = {"what", "is", "your", "the", "in", "for", "to", "or", "and", "of", "a", "an", "do", "you", "have", "please", "enter"}


def suggest_fact(label):
    if not label:
        return None
    pk = profile_key(label)
    if pk and pk in FACT_DEFINITIONS:
        return pk
    low = clean_txt(label)
    l_words = set(re.findall(r"\w+", low)) - STOP_WORDS
    if not l_words:
        return None
    best_k = None
    best_score = 0.0
    for key, phrases in answer_types.EXAMPLES.items():
        for phrase in phrases:
            p_words = set(phrase.split()) - STOP_WORDS
            if not p_words:
                continue
            overlap = p_words & l_words
            if overlap:
                score = len(overlap) / len(p_words)
            else:
                ratio = difflib.SequenceMatcher(None, phrase, low).ratio()
                score = ratio if ratio >= 0.6 else 0.0
            if score > best_score:
                best_score = score
                best_k = key
    return best_k if best_score >= 0.4 else None


def resolve_fact_value(me, fact_key, label=""):
    if not me or not fact_key:
        return None
    if fact_key == "_full_name":
        v = " ".join(x for x in (me.get("first_name"), me.get("last_name")) if x)
        return v or None
    if fact_key == "right_to_work_uk":
        return me.get("right_to_work_uk") or me.get("rtw_uk") or None
    if fact_key == "needs_sponsorship_uk":
        return me.get("needs_sponsorship_uk") or me.get("visa_sponsorship") or me.get("require_sponsorship") or None
    if fact_key == "right_to_work_us":
        return me.get("right_to_work_us") or None
    if fact_key == "needs_sponsorship_us":
        return me.get("needs_sponsorship_us") or me.get("visa_sponsorship_us") or None
    if fact_key == "right_to_work_eu":
        return me.get("right_to_work_eu") or None
    if fact_key == "needs_sponsorship_eu":
        return me.get("needs_sponsorship_eu") or me.get("visa_sponsorship_eu") or None
    if fact_key == "work_authorized_countries":
        return me.get("work_authorized_countries") or me.get("countries_right_to_work") or None
    return me.get(fact_key) or None


def is_phone_field(label):
    low = (label or "").lower()
    if re.search(r"\b(?:app|apps|application|applications|development|developer|software|programming|device|tech|framework|stack|engineer|engineering|experience)\b", low):
        return False
    clean = re.sub(r"[\*\:\(\)]|\b(required|optional)\b", " ", low).strip()
    n = norm(clean)
    if n in {"phone", "mobile", "telephone", "mobile phone", "contact number", "contact phone", "contact phone number",
             "phone number", "mobile number", "telephone number", "telephone no", "phone no", "mobile no",
             "cell phone", "cell number", "cell", "daytime phone", "evening phone", "home phone", "work phone"}:
        return True
    if re.search(r"\b(?:telephone|phone|mobile|cell)\s*(?:number|no\.?)\b", clean):
        return True
    if re.search(r"\bcontact\s*(?:phone\s*)?number\b", clean):
        return True
    return False


def is_applicant_email_field(label):
    low = (label or "").lower()
    # Reject referrer, referee, colleague, manager, or other employee emails
    if re.search(r"\b(?:referrer|referral|referee|reference|manager|supervisor|colleague|other employee|current employee|internal contact|emergency contact|emergency|recruiter)\b", low):
        return False
    clean = re.sub(r"[\*\:\(\)]|\b(required|optional)\b", " ", low).strip()
    n = norm(clean)
    if n in {"email", "e mail", "email address", "e mail address", "your email", "your email address",
             "personal email", "personal email address", "work email", "work email address",
             "university email", "university email address", "student email", "student email address",
             "school email", "college email", "primary email", "primary email address",
             "contact email", "contact email address", "confirm email", "confirm your email",
             "verify email", "re enter email", "re enter your email"}:
        return True
    if re.search(r"^(?:your\s+|personal\s+|work\s+|university\s+|student\s+|primary\s+|contact\s+)?e-?mail(?:\s+address)?$", clean):
        return True
    if re.search(r"^(?:confirm|re-?enter|verify)\s+(?:your\s+)?e-?mail(?:\s+address)?$", clean):
        return True
    return False


def visa_or_rtw_key(label):
    low = (label or "").lower()

    # Reject company name "Visa" (e.g. worked at Visa, join Visa)
    if re.search(r"\b(?:worked\s+(?:at|for)|work\s+(?:at|for)|join|joining|employed\s+by|career\s+at|position\s+at)\s+visa\b", low):
        return False
    if re.search(r"\b(?:at|for|join|joining)\s+visa\b(?!\s+(?:sponsorship|status|holder|type|category))", low):
        return False

    # Reject commercial, sales, brand or event sponsorship
    if re.search(r"\b(?:sponsorship\s+sales|sales|commercial|event|brand|corporate|sports?)\s+sponsorship\b|\bsponsorship\s+(?:sales|marketing|revenue|deals?|packages?)\b|\bexperience\s+with\s+sponsorship\b", low):
        return False

    # Reject reasonable adjustments queries with negative mentions
    if re.search(r"\b(?:reasonable\s+adjustments?|adjustments?|accommodations?)\b", low):
        return False
    if re.search(r"\bdo\s+not\s+include\s+(?:visa|relocation)\b", low):
        return False

    # Questions asking for details, visa type, expiry, or immigration status must return None (blank)
    if re.search(r"\b(?:please\s+provide|specify|indicate|state|give|enter)\s+(?:further\s+details|details|more\s+details|documentation|expiration|expiry|what\s+visa|visa\s+type|type\s+and\s+duration)\b", low):
        return None
    if re.search(r"\b(?:visa\s+type|type\s+of\s+visa|visa\s+expiry|expiry\s+date|expiration\s+date|immigration\s+status)\b", low):
        return None
    if re.search(r"\bdetails\s+of\s+(?:your\s+)?(?:work\s+permit|visa|immigration)\b", low):
        return None

    is_visa = bool(
        re.search(r"\b(?:require|need|seeking|seek|holds?|held|have|having|possess|eligible\s+for|transfer)\b[^\.\?\!]{0,60}\b(?:visa|sponsorship|work\s+permit|work\s+authori[sz]ation)\b", low) or
        re.search(r"\b(?:visa|sponsorship|work\s+permit)\b[^\.\?\!]{0,40}\b(?:required|needed|status|sponsorship|category|type|support)\b", low) or
        re.search(r"\bwhat\s+is\s+your\s+(?:current\s+)?visa\s+status\b", low) or
        re.search(r"\b(?:work\s+visa|visa\s+status|visa\s+sponsorship|visa\s+type|visa\s+category|visa\s+holder|tier\s*2|skilled\s+worker)\b", low) or
        re.search(r"\b(?:require|need)\s+[^\.\?\!]{0,20}\s*sponsorship\b", low) or
        re.search(r"\b(?:visa|immigration)\s+sponsorship\b", low)
    )

    is_rtw = bool(re.search(r"right to work|(authori[sz]ed|entitled|eligible|permitted) to work|legally (authori[sz]ed|entitled|eligible)|work authori[sz]ation|work permit", low))
    if not (is_visa or is_rtw):
        return None

    region = places.region(label)
    if region in ("other", "mixed"):
        return None
    suffix = "" if region in ("", "uk") else f"_{region}"
    if is_visa:
        return f"visa_sponsorship{suffix}"
    return f"right_to_work{suffix or '_uk'}"


# The question is about the applicant's own country, wherever the job is.
OWN_COUNTRY_RE = re.compile(
    r"\bcountry\s+of\s+(?:your\s+)?residence\b|"
    r"\bcountry\s+(?:in\s+which\s+|where\s+)?you\s+(?:currently\s+)?(?:reside|live|are\s+(?:currently\s+)?(?:based|living|residing))\b|"
    r"\bwhere\s+you(?:'re|\s+are)\s+planning\s+to\s+work\b")


def rtw_visa_fact_reply(label, me, job_region=""):
    """Yes/No for a right-to-work or sponsorship question, or None to leave it blank.

    The country comes from the question, else from the job (job_region, from places.region); when neither
    names one, UK/EU is assumed (the applicant's choice, 14 Dec).
    """
    if not label:
        return None
    low = clean_txt(label)

    # Exclusions: adjustments, relocation, Visa Inc, sales sponsorship, etc.
    if re.search(r"\b(?:reasonable\s+adjustments?|adjustments?|accommodations?)\b", low):
        return None
    if re.search(r"\bdo\s+not\s+include\s+(?:visa|relocation)\b", low):
        return None
    if re.search(r"\b(?:worked\s+(?:at|for)|work\s+(?:at|for)|join|joining|employed\s+by|career\s+at|position\s+at)\s+visa\b", low):
        return None
    if re.search(r"\b(?:at|for|join|joining)\s+visa\b(?!\s+(?:sponsorship|status|holder|type|category))", low):
        return None
    if re.search(r"\b(?:sponsorship\s+sales|sales|commercial|event|brand|corporate|sports?)\s+sponsorship\b|\bsponsorship\s+(?:sales|marketing|revenue|deals?|packages?)\b|\bexperience\s+with\s+sponsorship\b", low):
        return None

    # Attendance / hybrid office exclusions. "Office location" alone does not cancel a plainly legal question.
    if re.search(r"\b(?:days?\s+per\s+week|hybrid|commute|in\s+person|tied\s+to\s+the\s+office)\b", low):
        return None
    if re.search(r"\boffice\b", low) and not re.search(r"\b(?:legally|rights?\s+to\s+work|permission\s+to\s+work|authori[sz]\w+|visa|sponsor\w*)\b", low):
        return None

    # Open-ended details / multi-part explanation questions
    if re.search(r"\b(?:please\s+provide|specify|indicate|state|give|enter)\s+(?:further\s+details|details|more\s+details|documentation|expiration|expiry|what\s+visa|visa\s+type|type\s+and\s+duration)\b", low):
        return None
    if re.search(r"\b(?:visa\s+type|type\s+of\s+visa|visa\s+expiry|expiry\s+date|expiration\s+date|immigration\s+status)\b", low):
        return None
    if re.search(r"\bdetails\s+of\s+(?:your\s+)?(?:work\s+permit|visa|immigration)\b", low):
        return None
    if len(re.findall(r"\?", label)) > 1:
        return None

    # 1. Which countries question:
    if re.search(r"\b(?:which|what)\s+countr(?:y|ies)\b[^\.\?\!]{0,60}\b(?:rights? to work|permission to work|authorized|authorisation|permit|eligib|possess\s+the\s+right)\b", low) or \
       re.search(r"\bfor\s+which\s+countr(?:y|ies)\b", low):
        return resolve_fact_value(me, "work_authorized_countries")

    # Which country the question is about
    # "(e.g. H-1B)" is only an example: the job's location outranks it.
    region = places.region(re.sub(r"\(?\b(?:e\.g\.?|for example|such as)[^)?]*\)?", " ", label, flags=re.I))
    if not region and not job_region:
        region = places.region(label)
    if re.search(r"\bcurrently\s+(?:based|located|living)\s+in\b", low) and region not in ("", "uk"):
        return None                                   # also asks where you are, which this cannot say
    if not region:
        region = "uk" if OWN_COUNTRY_RE.search(low) else job_region or "uk"
    if region in ("other", "mixed"):
        return None

    # 2. Specific work permit check: "do you have / hold a current UK work permit?"
    if re.search(r"\b(?:have|hold|possess)\s+(?:a\s+)?(?:current\s+)?(?:uk\s+)?work\s+permit\b", low) and not re.search(r"\bwithout\b", low):
        return me.get("has_work_permit") or None

    # 3. Right to work WITHOUT sponsorship / able to work without permit
    is_without_sponsorship = bool(
        re.search(r"\b(?:without\s+(?:requiring\s+)?|not\s+requir(?:ing|e)\s+|no\s+need\s+for\s+|without\s+the\s+need\s+for\s+)(?:any\s+|a\s+|an\s+)?(?:current\s+or\s+future\s+)?(?:visa\s+|company\s+|employer\s+)?(?:sponsorship|work\s+permit|sponsor)\b", low) or
        re.search(r"\bwithout\s+(?:requiring|needing)\b[^\.\?\!]{0,40}\bto\s+sponsor\b", low) or
        re.search(r"\bwithout\s+(?:a\s+)?(?:work\s+)?permit\b", low) or
        re.search(r"\bnot\s+require\s+(?:visa\s+)?sponsorship\b", low)
    )

    # 4. Requires sponsorship
    is_requires_sponsorship = bool(
        re.search(r"\b(?:require|need|seeking)\b[^\.\?\!]{0,50}\b(?:visa|sponsorship|work\s+permit|visa\s+sponsor)\b", low) or
        re.search(r"\b(?:visa|sponsorship)\b[^\.\?\!]{0,30}\b(?:required|needed)\b", low) or
        re.search(r"\b(?:need|require)\s+a\s+work\s+visa\b", low) or
        re.search(r"\b(?:will\s+you\s+require\s+sponsorship|require\s+sponsorship\s+in\s+the\s+future)\b", low) or
        re.search(r"\b(?:require|need)\b[^\.\?\!]{0,50}\bto\s+sponsor\b", low)
    ) and not is_without_sponsorship

    # 5. Right to work / legally authorized
    is_rtw = bool(
        re.search(r"\b(?:rights? to work|permission to work|(?:authori[sz]ed|entitled|eligible|permitted)\s+to\s+work|(?:can|could)\s+(?:you\s+)?(?:confirm\s+)?(?:you\s+)?(?:can\s+)?work\s+in\s+the\s+(?:uk|united\s+kingdom)|legally\s+(?:authori[sz]ed|entitled|eligible)|work\s+authori[sz]ation|hold\s+(?:the\s+)?rights?\s+to\s+work|permission\s+to\s+work)\b", low)
    )

    # "Able to work" alone is about hours or offices; it counts only next to right/permit/visa/sponsorship.
    if re.search(r"\bable\s+to\s+work\b", low) and re.search(r"\b(?:right|permit|visa|sponsor\w*|legally|lawfully)\b", low):
        is_rtw = True

    rtw_val = resolve_fact_value(me, f"right_to_work_{region}")
    sponsor_val = resolve_fact_value(me, f"needs_sponsorship_{region}")

    if is_without_sponsorship and is_rtw:
        if rtw_val is None or sponsor_val is None:
            return None
        ans = "Yes" if (rtw_val.lower() == "yes" and sponsor_val.lower() == "no") else "No"
        return ans

    if is_requires_sponsorship:
        return sponsor_val

    if is_rtw:
        return rtw_val

    return None


FILE_FIELDS = {"resume": "cv_file", "cover_letter": "cover_letter_file"}


def file_field_key(field):
    clean_f = re.sub(r"^p\d+:", "", (field or "").strip()).lower()
    return FILE_FIELDS.get(clean_f) or FILE_FIELDS.get(field) or ""


def profile_key(label):
    if not label:
        return None
    low = clean_txt(label)
    clean = re.sub(r"[\*\:\(\)\?]|\b(required|optional)\b", " ", low).strip()

    # What limits availability is not a start date
    if re.search(r"\brestrictions?\s+on\s+(?:your\s+)?availability\b", low):
        return None

    # Pronunciation exclusion
    if re.search(r"\bpronounc\w*\b|\bpronunciation\b", low):
        return None

    # Referral/post/reshare exclusion
    if re.search(r"\blinkedin\b", low) and re.search(r"\b(?:referred|referral|referrer|post|reshare|friend|colleague|connection)\b", low):
        return None

    # GPA scale exclusion
    if re.search(r"\bscale\b", low) and re.search(r"\bgpa\b", low):
        return None

    # Conditional / previous employment history start date exclusion
    if re.search(r"\b(?:employment\s+history|previous\s+employment|function\s+held|end\s+date)\b", low):
        return None

    # Conditional work pass exclusion
    if re.search(r"\b(?:holder\s+of\s+a\s+valid\s+work\s+pass|ministry\s+of\s+manpower)\b", low):
        return None

    if is_phone_field(label):
        return "phone"

    if is_applicant_email_field(label):
        return "email"

    vk = visa_or_rtw_key(label)
    if vk:
        return vk

    for pat, key in answer_types.RULES:
        if re.search(pat, low) or re.search(pat, clean):
            return key
    return None


# ---------------------------------------------------------------- Greenhouse reader
def gh_fetch(slug, num):
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{num}?questions=true"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None          # job taken down
        raise


def gh_questions(d):
    out, pos = [], 0
    for q in d.get("questions", []) + (d.get("location_questions") or []):
        label = (q.get("label") or "").strip()
        fields = q.get("fields") or []
        types = [f.get("type") for f in fields]
        for f in fields:
            t, name = f.get("type"), f.get("name")
            if t == "textarea" and "input_file" in types:
                continue                                  # CV / cover letter: the file box is enough
            if name in ("latitude", "longitude"):
                continue                                  # filled by the page itself when a city is picked
            if name == "location":
                kind = "location"
            elif t == "input_file":
                kind = "file"
            elif t == "textarea":
                kind = "written"
            elif t in ("multi_value_single_select", "multi_value_multi_select"):
                kind = "choice" if t.endswith("single_select") else "multichoice"
            else:
                kind = "text"
            opts = [v.get("label") for v in f.get("values") or []]
            pos += 1
            out.append((pos, name, label, kind, int(bool(q.get("required"))), json.dumps(opts), word_limit(label)))
    return out


def read_greenhouse_job(key):
    """Read questions for a Greenhouse job via boards API; returns state ('read', 'gone', 'error')."""
    c = db()
    site, jid = key.split(":", 1)
    row = c.execute("select form_url, title, company, score, band, deadline from jobs where key=?", (key,)).fetchone()
    if not row:
        from desk import row_by_key
        r = row_by_key(key) or {}
        form_url = r.get("form_url", "")
        au = r.get("apply_url", "")
        ju = r.get("job_url", "")
        title = r.get("title", "")
        comp = r.get("company", "")
        score = r.get("score")
        band = r.get("band", "")
        cd = r.get("deadline_raw", "")
    else:
        form_url, title, comp, score, band, cd = row
        au = ju = ""
    ids = greenhouse_ids(jid, au, ju, form_url)
    if not ids and form_url:
        m = re.search(r"job-boards\.greenhouse\.io/([^/]+)/jobs/(\d+)", form_url)
        if m:
            ids = (m.group(1), m.group(2))
    if not ids:
        c.close()
        return "error"
    try:
        d = gh_fetch(*ids)
    except Exception:
        c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (key, site, jid, "Greenhouse", form_url, title, comp, score, band, cd, "error", datetime.now().isoformat(timespec="seconds")))
        c.commit()
        c.close()
        return "error"

    state = "gone" if d is None else "read"
    form = (d or {}).get("absolute_url") or form_url or f"https://job-boards.greenhouse.io/{ids[0]}/jobs/{ids[1]}"
    deadline = ((d or {}).get("application_deadline") or cd or "")[:10]
    c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (key, site, jid, "Greenhouse", form, title, comp, score, band, deadline, state, datetime.now().isoformat(timespec="seconds")))
    c.execute("delete from questions where key=?", (key,))
    if d:
        for qrow in gh_questions(d):
            c.execute("insert into questions values(?,?,?,?,?,?,?,?)", (key,) + qrow)
    c.commit()
    c.close()
    return state


# ---------------------------------------------------------------- extract
def candidate_jobs(bands, only=None):
    """Open, non-duplicate jobs in the wanted bands, with their links (read-only from the source DBs)."""
    import sources
    S = sqlite3.connect(f"file:{ROOT / 'relevance' / 'scores.sqlite'}?mode=ro", uri=True)
    status = {}
    if (ROOT / "lifecycle.sqlite").exists() and (ROOT / "lifecycle.sqlite").stat().st_size > 0:
        try:
            L = sqlite3.connect(f"file:{ROOT / 'lifecycle.sqlite'}?mode=ro", uri=True)
            status = {(s, j): st for s, j, st in L.execute("select site, job_id, status from status")}
        except sqlite3.OperationalError:
            pass
    want = {}
    q = "select site, job_id, title, company, score, band from scores where dup = 0 and band in (%s)" % ",".join("?" * len(bands))
    try:
        rows = S.execute(q, bands).fetchall()
    except sqlite3.OperationalError:
        rows = []
    for site, jid, title, comp, score, band in rows:
        if only and (site, jid) != only:
            continue
        if status.get((site, jid)) == "closed":
            continue
        want.setdefault(site, {})[jid] = (title, comp, score, band)
    for site, jobs in want.items():
        path = None
        if site in sources.SOURCES:
            try:
                path = sources.db_path(site)
            except Exception:
                path = None
        if not path or not os.path.exists(path):
            cands = [p for p in (ROOT / site).glob("*.sqlite") if p.stat().st_size > 0]
            path = str(max(cands, key=lambda p: p.stat().st_size)) if cands else None
        if not path:
            continue
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        for jid, ju, au, cd in c.execute("select job_id, job_url, apply_url, closing_date from jobs"):
            if jid in jobs:
                title, comp, score, band = jobs[jid]
                yield site, jid, ju or "", au or "", cd or "", title, comp, score, band


def cmd_extract(a):
    c = db()
    only = tuple(a.job.split(":", 1)) if a.job else None
    found = done = gone = 0
    if a.browser:
        return extract_browser(a)
    other = {"found": 0, "done": 0, "gone": 0}
    for site, jid, ju, au, cd, title, comp, score, band in candidate_jobs(a.bands, only):
        plat = platform_of(au, ju, jid)
        if plat != "Greenhouse":
            if not a.greenhouse_only:
                extract_other(a, c, other, site, jid, ju, au, cd, title, comp, score, band)
            continue
        if a.platforms and "Greenhouse" not in a.platforms:
            continue
        ids = greenhouse_ids(jid, au, ju)
        if not ids:
            continue
        key = f"{site}:{jid}"
        found += 1
        if not a.refresh and c.execute("select 1 from jobs where key=? and state!='error'", (key,)).fetchone():
            continue
        if a.limit and done >= a.limit:
            break
        try:
            d = gh_fetch(*ids)
        except Exception as e:
            c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
                      (key, site, jid, plat, "", title, comp, score, band, cd, "error", datetime.now().isoformat(timespec="seconds")))
            print(f"[{done + 1}] ERROR {comp} - {title}: {e}", flush=True)
            done += 1
            continue
        state = "gone" if d is None else "read"
        form = (d or {}).get("absolute_url") or f"https://job-boards.greenhouse.io/{ids[0]}/jobs/{ids[1]}"
        deadline = ((d or {}).get("application_deadline") or cd or "")[:10]
        c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (key, site, jid, plat, form, title, comp, score, band, deadline, state, datetime.now().isoformat(timespec="seconds")))
        c.execute("delete from questions where key=?", (key,))
        if d:
            for row in gh_questions(d):
                c.execute("insert into questions values(?,?,?,?,?,?,?,?)", (key,) + row)
        else:
            gone += 1
        done += 1
        nq = c.execute("select count(*), sum(kind='written') from questions where key=?", (key,)).fetchone()
        print(f"[{done}] {state:4} {band:8} {comp} - {title}: {nq[0]} questions, {nq[1] or 0} written", flush=True)
        c.commit()
        time.sleep(a.delay)
    c.commit()
    print(f"Summary: {found} Greenhouse jobs in the chosen bands, {done} read now ({gone} taken down).")
    if not a.greenhouse_only:
        print(f"Other platforms: {other['found']} jobs with a filler, {other['done']} read now ({other['gone']} taken down). "
              f"Jobs marked 'browser' get their questions from  apply.py extract --browser  or the first fill.")


# ---------------------------------------------------------------- other platforms (fillers/)
PORTALS = HERE / "portals.sqlite"
_PORTALS = {}


def portal(site, jid):
    """(final_url, platform) found by resolve_portals.py, or ('', '')."""
    if not _PORTALS and PORTALS.exists() and PORTALS.stat().st_size > 0:
        try:
            P = sqlite3.connect(f"file:{PORTALS}?mode=ro", uri=True)
            _PORTALS.update({(s, j): (u or "", pl or "") for s, j, u, pl in P.execute("select site, job_id, final_url, platform from portals")})
        except sqlite3.OperationalError:
            pass
        _PORTALS.setdefault(("", ""), ("", ""))
    return _PORTALS.get((site, jid), ("", ""))


def has_filler(plat):
    import fillers
    return plat == "Greenhouse" or bool(fillers.name_for(plat))


def job_platform(site, jid, ju="", au=""):
    purl, pplat = portal(site, jid)
    plat = platform_of(au, ju, jid)
    if plat == "Greenhouse":
        return plat, au or ju
    return (pplat or plat), (purl or au or ju)


def extract_other(a, c, cnt, site, jid, ju, au, cd, title, comp, score, band):
    import fillers
    plat, url = job_platform(site, jid, ju, au)
    if (a.platforms and plat not in a.platforms) or not url:
        return
    mod = fillers.get(plat)
    if not mod:
        return
    key = f"{site}:{jid}"
    cnt["found"] += 1
    if not a.refresh and c.execute("select 1 from jobs where key=? and state!='error'", (key,)).fetchone():
        return
    if a.limit and cnt["done"] >= a.limit:
        return
    job = {"key": key, "site": site, "job_id": jid, "url": url, "title": title, "company": comp, "deadline": cd}
    now = datetime.now().isoformat(timespec="seconds")
    try:
        r = mod.read(job) if hasattr(mod, "read") else None
    except Exception as e:
        c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (key, site, jid, mod.NAME, url, title, comp, score, band, cd, "error", now))
        print(f"[{cnt['done'] + 1}] ERROR {plat} {comp} - {title}: {type(e).__name__}: {str(e)[:100]}", flush=True)
        cnt["done"] += 1
        c.commit()
        return
    if r is None:
        r = {"state": "browser", "form_url": getattr(mod, "form_url", lambda u: u)(url), "deadline": cd, "questions": []}
    c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (key, site, jid, mod.NAME, r["form_url"], title, comp, score, band, (r.get("deadline") or cd or "")[:10], r["state"], now))
    c.execute("delete from questions where key=?", (key,))
    for row in r["questions"]:
        c.execute("insert or replace into questions values(?,?,?,?,?,?,?,?)", (key,) + tuple(row))
    cnt["done"] += 1
    cnt["gone"] += r["state"] == "gone"
    nq = len(r["questions"])
    print(f"[{cnt['done']}] {r['state']:7} {mod.NAME:15} {band:8} {comp} - {title}: "
          f"{nq if r['state'] == 'read' else '-'} questions", flush=True)
    c.commit()
    time.sleep(a.delay)


def cdp_alive(cdp=CDP):
    try:
        with urllib.request.urlopen(cdp.rstrip("/") + "/json/version", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def ensure_window(cdp):
    """A Chrome with every window closed still answers on the port, but Playwright cannot connect to it: open one."""
    try:
        base = cdp.rstrip("/")
        with urllib.request.urlopen(base + "/json/list", timeout=5) as r:
            if any(t.get("type") == "page" for t in json.load(r)):
                return True
        with urllib.request.urlopen(urllib.request.Request(base + "/json/new?about:blank", method="PUT"), timeout=10):
            pass
        time.sleep(1)
    except Exception as ex:
        print(f"  !  could not open a window in the apply Chrome: {ex}")
    return True


# Without these, a Chrome window that is covered or behind stops drawing and clicks on the form time out.
HIDDEN_OK = ["--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
             "--disable-background-timer-throttling"]


def open_tab(ctxb):
    """A new tab behind the current one. ctxb.new_page() would pull Chrome in front of whatever Alex is doing."""
    session = ctxb.browser.new_browser_cdp_session()
    with ctxb.expect_page() as new:
        session.send("Target.createTarget", {"url": "about:blank", "background": True})
    session.detach()
    return new.value


def show_if_hidden(page):
    """Bring the tab forward only if it cannot be filled where it is (a Chrome started without HIDDEN_OK)."""
    if page.evaluate("document.visibilityState") == "hidden":
        page.bring_to_front()


def ensure_apply_chrome(cdp=CDP, wait=20):
    """True when the apply Chrome answers on cdp. If it is not running and cdp is the standard apply Chrome (port 9224),
    start it the way open_chrome_apply.command does and wait for it. Other ports are never started."""
    if cdp_alive(cdp):
        return ensure_window(cdp)
    if cdp != CDP or sys.platform != "darwin":
        return False
    subprocess.Popen(["open", "-g", "-na", "Google Chrome", "--args", "--remote-debugging-port=" + CDP.rsplit(":", 1)[1],
                      f"--user-data-dir={CHROME_PROFILE}", *HIDDEN_OK, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + wait
    while time.time() < end:
        if cdp_alive(cdp):
            return ensure_window(cdp)
        time.sleep(0.5)
    return False


def connect_chrome(p, cdp):
    ensure_apply_chrome(cdp)
    try:
        return p.chromium.connect_over_cdp(cdp)
    except Exception:
        sys.exit("The apply Chrome is not open. Double-click apply/open_chrome_apply.command first.")


def extract_browser(a):
    """Open each 'browser' job of a public-form platform, go to the form, record page 1's questions. Types nothing."""
    import fillers
    from fillers import engine
    from playwright.sync_api import sync_playwright
    c = db()
    rows = c.execute("select key, platform, form_url, company, title from jobs where state='browser' order by score desc").fetchall()
    rows = [r for r in rows if fillers.get(r[1]) and not getattr(fillers.get(r[1]), "ACCOUNT", True)
            and (not a.platforms or r[1] in a.platforms) and (not a.job or r[0] == a.job)]
    if a.limit:
        rows = rows[:a.limit]
    print(f"{len(rows)} public forms to read in the browser.")
    with sync_playwright() as p:
        ctxb = connect_chrome(p, a.cdp).contexts[0]
        for n, (key, plat, url, comp, title) in enumerate(rows, 1):
            mod = fillers.get(plat)
            page = ctxb.new_page()
            try:
                resp = page.goto(url, wait_until="domcontentloaded", timeout=45000)
                back = re.sub(r"/(applications/new|application|apply/?)$", "", url.split("?")[0])
                if resp is not None and resp.status >= 400 and back != url.split("?")[0]:
                    page.goto(back, wait_until="domcontentloaded", timeout=45000)   # form link 404: start from the job page
                ctx = {"page": page, "me": {}, "test": True}
                if hasattr(mod, "start"):
                    mod.start(page, ctx)
                page = ctx.get("page", page)
                page.wait_for_timeout(2500)
                fields = [f for f in engine.scan(page) if f.get("type") != "password"]
                if not fields and engine.job_gone(page):
                    c.execute("update jobs set state='gone' where key=?", (key,))
                    c.commit()
                    print(f"[{n}] gone    {plat:15} {comp} - {title}: the site says it is closed", flush=True)
                    continue
                c.execute("delete from questions where key=?", (key,))
                engine.record(c, key, 1, fields)
                print(f"[{n}] {plat:15} {comp} - {title}: {len(fields)} questions on page 1", flush=True)
            except Exception as e:
                print(f"[{n}] ERROR {plat} {comp} - {title}: {type(e).__name__}: {str(e)[:100]}", flush=True)
            finally:
                try:
                    page.close()
                except Exception:
                    pass
            time.sleep(a.delay)


# ---------------------------------------------------------------- answers
def answer_tag(ans, src):
    """Short tag: stored / past / guess / blank."""
    if ans is None:
        return "blank"
    if not src:
        return "guess"
    s = src.lower()
    if "agreement" in s:
        return "guess"          # shown under "check this" so it is read before Submit
    if "applicant.json" in s or "stored" in s:
        return "stored"
    if "your answer" in s or "past" in s or "saved" in s or "reused" in s:
        return "past"
    if "guess" in s:
        return "guess"
    return "stored"


AGREE_RE = re.compile(
    r"^\W*(i (acknowledge|agree|consent|confirm|certify|declare|understand|have read|hereby)|by (submitting|checking|ticking|clicking)|"
    r"please (confirm|acknowledge|review|tick)|acknowledg|consent\b|declaration)|privacy (notice|policy|statement)|"
    r"\b(acknowledge|consent to)\b|data protection|terms and conditions", re.I)
# Statements a tick must not vouch for: facts about skills or places, and marketing opt-ins.
NOT_AGREE_RE = re.compile(
    r"\b(salary|text messag\w*|sms|whatsapp|marketing|newsletter)\b|"
    r"\d+\+?\s*years\b.{0,60}\bexperience\b|\byou have\b.{0,60}\bexperience\b", re.I)
CLAIM_RE = re.compile(r"\b(experience|years|qualification|degree|certification|fluent|speak|licen[cs]e|clearance|"
                      r"based in|located|commut|relocat)", re.I)      # only in a short statement; legal text mentions these


def _same_wording(a, b):
    """True when two texts are the same question apart from spacing, case, and a trailing * or 'required'."""
    def norm(s):
        s = re.sub(r"\s+", " ", str(s or "")).strip().lower()
        return re.sub(r"[\s*:.]*(required)?[\s*:.]*$", "", s)
    return norm(a) == norm(b)


def is_agreement(label, kind, options=None):
    """An agree / acknowledge / consent box or list, which is ticked (the applicant's choice, 14 Dec)."""
    if kind not in ("choice", "multichoice", "checkbox", "radio") or re.search(r"e-?signature|^signature\b|sign your name", label, re.I):
        return False
    opts = [o for o in options or [] if str(o) != "1" and _same_wording(o, label) is False]   # a lone box's choice is its own text
    consent = all(re.search(r"^\W*(yes|no|i |we |acknowledg|confirm|consent|agree|accept|continue|do not|don't)", o, re.I) for o in opts)
    if not consent or NOT_AGREE_RE.search(label) or (len(label) < 200 and CLAIM_RE.search(label)):
        return False
    short = any(re.search(r"^\W*(i )?(have read (and |& )?)?(understand and )?(acknowledge|confirm|consent|agree|accept|continue)", o, re.I)
                for o in opts)
    return bool(short or AGREE_RE.search(label) or is_declaration_or_signature(label))


def work_status_choice(me, key, label, options, reply):
    """A right-to-work question whose choices are sentences: the sentence that is true, or None."""
    if not options or not answer_types.is_status_list(options):
        return None
    low = clean_txt(label)
    if re.search(r"\b(clearance|adjustments?|relocat\w*)\b", low):
        return None
    if reply is None and not re.search(r"right to work|work(ing)? (authori[sz]|eligib|status|right)|authori[sz]\w+|sponsor|visa|employment eligibility", low):
        return None
    region = places.region(re.sub(r"\(?\b(?:e\.g\.?|for example|such as)[^)?]*\)?", " ", label, flags=re.I)) or job_region(key)
    region = region or places.region(" ".join(options)) or "uk"
    if region not in ("uk", "eu", "us"):
        return None
    needs = me.get(f"needs_sponsorship_{region}")
    if needs not in ("Yes", "No"):
        return None
    return answer_types.pick_status(needs == "Yes", options, reply)


def answer_for(c, me, key, company, field, label, kind, options=None, ai=False):
    """(answer, where it came from) or (None, None).
    ai: ask the AI for the type of a wording nothing else knows (only the form filler does).
    With the form's choices, the answer is the choice that says it, where one is known.
    Tags: stored / past / guess / blank.
    """
    ans, src, fact = _answer_for(c, me, key, company, field, label, kind, options, ai)
    if ans is None or not options:
        return ans, src
    chosen = answer_types.pick(fact, ans, options) if fact else None
    return (chosen or ans), src


def type_answer(me, fact, label):
    """The stored or fixed answer of a type."""
    if fact == "age":
        age = answer_types.age_on(me.get("date_of_birth"))
        return str(age) if age else None
    if fact in answer_types.FIXED:
        return answer_types.FIXED[fact]
    return resolve_fact_value(me, fact, label)


def typed_answer(me, key, company, label, kind, options, fact):
    """The answer of a type chosen for this wording (your link, or the AI), with the same checks as the rules."""
    country = re.match(r"(right_to_work|needs_sponsorship)_(uk|us|eu)$", fact)
    if country:
        region = places.region(label) or job_region(key) or "uk"
        return resolve_fact_value(me, f"{country[1]}_{region}", label) if region in ("uk", "us", "eu") else None
    return topic_answer(me, key, company, label, "text" if kind == "written" else kind, options, fact)[0]


def topic_answer(me, key, company, label, kind, options, fact=None):
    """(answer, type) for a question checked before the right-to-work and profile rules.

    (None, type) means the type is known but must stay blank; (None, None) means not one of these.
    """
    fact = fact or answer_types.topic_of(label, options)
    if fact == "lives_here" and (kind in ("text", "written") or re.search(r"\b(where|which)\b", label, re.I)):
        fact = None
    if not fact or (kind == "written" and fact not in ("notice_period", "non_compete")):
        return None, None
    low = clean_txt(label)
    region, job = places.region(label), job_region(key)
    if fact in ("lives_here", "office_days", "relocation", "travel_for_work"):
        # "based in London or willing to relocate?" is about where the applicant already is.
        if fact == "relocation" and re.search(r"\b(based|located|live|living|reside)\b", low) and re.search(r"\blondon\b", low):
            fact = "lives_here"
        home = answer_types.near_home(label, region, job, job_location(key))
        if fact in ("lives_here", "office_days") and not home:
            return None, fact
        # "Do you live near the office, or would you move?" has no single true answer when the office may be near.
        if fact == "relocation" and home and re.search(r"\b(commut\w+|based|located|live|living|reside|without)\b", low):
            return None, fact
        if re.search(r"\b(visa|sponsor\w*|right to work|work permit)\b", low):
            return None, None
        if re.search(r"\bhow many\b", low):
            return None, fact
    if fact == "visa_type":
        if not options or (region or job or "uk") not in ("uk", "eu"):
            return None, fact
        return "British citizen", fact
    if fact == "non_compete":
        return me.get(fact), fact
    # "No" to texts, unless the form says the application needs a yes: then it is the applicant's call.
    if fact == "sms_updates" and re.search(r"\b(must|required to|need to)\b.{0,40}\b(proceed|continue|apply|yes|agree)\b", low):
        return None, fact
    if fact == "language_skill":
        spoken = [w.strip().lower() for w in (me.get("languages") or "").split(";") if w.strip()]
        asked = re.findall(r"\b(english|french|spanish|italian|german|mandarin|cantonese|arabic|portuguese|dutch|japanese|korean|russian|polish|hindi)\b", low)
        if not spoken or not asked:
            return None, fact
        known = [a in spoken for a in asked]
        either = re.search(r"\bor\b", low) and not re.search(r"\band\b", low)
        return ("Yes" if (any(known) if either else all(known)) else "No"), fact
    if fact == "languages" and re.search(r"native|mother tongue", low):
        return ("English" if me.get("english_level") == "Native" else None), fact
    if fact == "worked_here":
        return ("No" if answer_types.about_this_employer(label, company) else None), fact
    return type_answer(me, fact, label), fact


# Past or present employment with a company; "why do you want to work for" is not one.
WORKED_RE = re.compile(
    r"\b(have you|did you|you have|you've)\b.{0,60}\b(worked|been employed|interned|consulted)\b|"
    r"\bare you\b.{0,30}\b(currently|previously)\b.{0,20}\b(employed|working|interning|consulting)\b|"
    r"\bare you\b.{0,20}\b(current|former)\b.{0,30}\bemployee\b|\bhave you had\b.{0,30}\bemployment (with|at)\b|"
    r"\b(previously|ever) (been )?(employed|worked)\b|\b(former|current) employee of\b|"
    r"\bbeen employed (by|at)\b.{0,60}\b(before|previously|past)\b", re.I)


def _answer_for(c, me, key, company, field, label, kind, options, ai=False):
    """(answer, source, type) behind answer_for."""
    if not label and kind != "file":
        return None, None, None

    low = clean_txt(label)

    # 1. Agreements are ticked (listed for the applicant to read); signatures and typed declarations never
    if is_agreement(label, kind, options):
        if re.search(r"\b(visa|sponsor\w*|right to work)\b", low) and (places.region(label) or job_region(key) or "uk") not in ("uk", "eu"):
            return None, None, None
        lone = [str(o) for o in options or [] if str(o) != "1"]
        return (lone[0] if len(lone) == 1 else "Yes"), "agreement: read it", "agree"   # a lone box's only choice is its own sentence
    if is_declaration_or_signature(label):
        return None, None, None

    # A wording the applicant linked to a type by hand beats every rule below.
    fk = get_fact_link(c, label) if kind != "file" else None
    if fk:
        val = typed_answer(me, key, company, label, kind, options, fk)
        return (val, f"applicant.json ({fk})", fk) if val else past_answer(c, company, label, kind)

    # 2. What limits availability is not stored
    if re.search(r"\brestrictions?\s+on\s+(?:your\s+)?availability\b", low):
        return None, None, None

    # 3. Pronunciation is not pronouns
    if re.search(r"\bpronounc\w*\b|\bpronunciation\b", low):
        return None, None, None

    # 4. Referral / post / reshare questions must not match profile
    if re.search(r"\blinkedin\b", low) and re.search(r"\b(?:referred|referral|referrer|post|reshare|friend|colleague|connection)\b", low):
        return None, None, None

    # 5. GPA scale is not grade
    if re.search(r"\bscale\b", low) and re.search(r"\bgpa\b", low):
        return None, None, None

    # 6. Multi-part questions with multiple question marks stay blank
    if len(re.findall(r"\?", label or "")) > 1:
        return None, None, None

    # 7. Previous employment history start date exclusion
    if re.search(r"\b(?:employment\s+history|previous\s+employment|function\s+held|end\s+date)\b", low) and answer_types.topic_of(label, options) != "worked_here":
        return None, None, None

    # 8. Conditional work pass details exclusion
    if re.search(r"\b(?:holder\s+of\s+a\s+valid\s+work\s+pass|ministry\s+of\s+manpower)\b", low):
        return None, None, None

    # A former or second nationality is not the stored one.
    if re.search(r"\b(?:previously|formerly|ever)\s+held\b|\b(?:other|additional|dual|second)\s+(?:nationalit|citizenship)", low):
        return None, None, None

    # 9. File fields
    if kind == "file":
        fk = file_field_key(field)
        p = me.get(fk, "") if fk else ""
        return (p, "applicant.json", None) if p else (None, None, None)

    # 11. Phone
    if is_phone_field(label):
        p = me.get("phone")
        if p:
            return p, "applicant.json", "phone"

    # 12. Email
    if is_applicant_email_field(label):
        e_val = me.get("email")
        if e_val:
            return e_val, "applicant.json", "email"

    # 13. Topics with their own stored answer
    val, fact = topic_answer(me, key, company, label, kind, options)
    if fact:
        return (val, "applicant.json", fact) if val else past_answer(c, company, label, kind)
    if WORKED_RE.search(label) and answer_types.about_this_employer(label, company) and not re.search(r"\b(visa|right to work)\b\s*(sponsor|status)", low):
        if not re.search(r"\b(right to work|sponsor\w*|authori[sz]\w+|experience)\b", low):
            return "No", "applicant.json", "worked_here"

    # 14. RTW / Visa facts
    rtw_ans = rtw_visa_fact_reply(label, me, job_region(key))
    status = work_status_choice(me, key, label, options, rtw_ans)
    if status:
        return status, "applicant.json", None
    if rtw_ans is not None:
        return rtw_ans, "applicant.json", None
    # A visa / right-to-work question we chose not to answer stays blank: do not let the
    # profile rules or saved past answers fill it with a yes/no that does not fit the question.
    if visa_or_rtw_key(label) is not False and re.search(
            r"\b(?:visa|work\s+permit|right\s+to\s+work|immigration|sponsor\w*|work\s+authori[sz]ation|"
            r"(?:authori[sz]ed|entitled|eligible|permitted)\s+to\s+work)\b", low):
        return None, None, None

    # Schooling before university (e.g. "year you graduated high school") is not in the profile.
    if re.search(r"\b(?:high\s+school|secondary\s+school|sixth\s+form|a[- ]levels?|gcses?)\b", low):
        return None, None, None

    # 14. Profile rules
    pk = profile_key(label)
    if pk:
        val = type_answer(me, pk, label)
        if val:
            return val, "applicant.json", pk

    # 15. Past answers
    found = past_answer(c, company, label, kind)
    # 16. A wording nothing above knows: the AI picks its type, the answer stays the applicant's own.
    if found[0] is None and ai and not pk and kind not in ("written", "file"):
        fact = wording_ai.suggest(label, options)
        val = typed_answer(me, key, company, label, kind, options, fact) if fact else None
        if val:
            return val, f"guess: AI read this as {fact}", fact
    return found


def past_answer(c, company, label, kind):
    """(answer, source, type) from the applicant's saved answers: this company's first."""
    n = norm(label)
    try:
        r = c.execute("select answer from answers where scope=? and qtext=?", (norm(company), n)).fetchone()
        if r and r[0]:
            return r[0], "past: company", None
        # Reused answers: never reuse employer-specific answers ("Why us?") or written answers
        if kind != "written" and not is_employer_specific(label):
            r = c.execute("select answer from answers where scope='*' and qtext=?", (n,)).fetchone()
            if r and r[0]:
                return r[0], "past: reused", None
    except Exception:
        pass

    return None, None, None


def load_me(test=False):
    p = HERE / ("applicant.test.json" if test else "applicant.json")
    if not p.exists():
        return {}
    data = {k: v for k, v in json.load(open(p)).items() if not k.startswith("_")}
    if "visa_sponsorship" in data and "needs_sponsorship_uk" not in data:
        data["needs_sponsorship_uk"] = data["visa_sponsorship"]
    if "needs_sponsorship_uk" in data and "visa_sponsorship" not in data:
        data["visa_sponsorship"] = data["needs_sponsorship_uk"]
    if data.get("right_to_work_uk") == "Yes" and "work_authorized_countries" not in data:
        data["work_authorized_countries"] = "United Kingdom"
    return data


def save_me(data, test=False):
    p = HERE / ("applicant.test.json" if test else "applicant.json")
    cur = json.load(open(p)) if p.exists() else {}
    for k, v in data.items():
        if not k.startswith("_"):
            cur[k] = v
    with open(p, "w", encoding="utf-8") as f:
        json.dump(cur, f, indent=2, ensure_ascii=False)


def cmd_todo(a):
    c, me = db(), load_me(a.test)
    rows, seen, uses, strong = [], set(), {}, {}
    missing_profile = {}
    for key, comp, title, band, dl in c.execute("select key, company, title, band, deadline from jobs where state in ('read', 'browser') "
                                                "order by score desc"):
        for field, label, kind, req, opts, wl in c.execute(
                "select field, label, kind, required, options, word_limit from questions where key=? order by pos", (key,)).fetchall():
            if not req and kind == "written":
                pass
            elif not req:
                continue
            if answer_for(c, me, key, comp, field, label, kind)[0] is not None:
                continue
            pk = profile_key(label)
            if pk:
                if not me.get(pk):
                    missing_profile.setdefault(pk, set()).add(key)
                continue                       # comes from applicant.json once that is filled in
            if kind == "file":
                fk = file_field_key(field)
                if fk and not me.get(fk):
                    missing_profile.setdefault(fk, set()).add(key)
                continue
            scope = comp if kind == "written" else "*"
            dedup = (norm(scope), norm(label))
            uses.setdefault(dedup, set()).add(key)
            if band == "Strong":
                strong.setdefault(dedup, set()).add(key)
            if dedup in seen:
                continue
            seen.add(dedup)
            o = json.loads(opts)
            rows.append({"company": scope if kind == "written" else "(any company)", "job": f"{comp} - {title}" if kind == "written" else "",
                         "deadline": dl if kind == "written" else "", "question": label, "type": kind, "required": "yes" if req else "no",
                         "word_limit": wl or "", "options": " | ".join(o[:40]), "your_answer": "", "_k": dedup})
    for r in rows:
        k = r.pop("_k")
        r["jobs_it_unlocks"] = len(uses[k])
        r["strong_jobs"] = len(strong.get(k, ()))
    rows.sort(key=lambda r: (r["type"] == "written", -r["strong_jobs"], -r["jobs_it_unlocks"], r["company"]))
    order = ["jobs_it_unlocks", "strong_jobs", "type", "question", "options", "word_limit", "your_answer", "company", "job", "deadline", "required"]
    rows = [{k: r[k] for k in order} for r in rows]
    with open(TODO, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["question"])
        w.writeheader()
        w.writerows(rows)
    nw = sum(r["type"] == "written" for r in rows)
    print(f"Wrote {TODO.name}: {len(rows)} questions to answer ({len(rows) - nw} choice/short ones answered once for every job, "
          f"{nw} written answers per company). Fill the 'your_answer' column, save, then run: apply.py import")
    if missing_profile:
        print(f"\nMissing profile fields in applicant.json needed by open jobs:")
        for pk, keys in sorted(missing_profile.items(), key=lambda kv: -len(kv[1])):
            print(f"  - {pk:25} needed by {len(keys)} job(s)")


def cmd_import(a):
    c, n = db(), 0
    with open(a.file or TODO, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ans = (r.get("your_answer") or "").strip()
            if not ans:
                continue
            scope = "*" if r["company"] == "(any company)" else norm(r["company"])
            c.execute("insert or replace into answers values(?,?,?,?)", (scope, norm(r["question"]), ans, datetime.now().isoformat(timespec="seconds")))
            n += 1
    c.commit()
    print(f"Saved {n} answers.")


def readiness(c, me, key, comp):
    missing = []
    for field, label, kind, req in c.execute("select field, label, kind, required from questions where key=? order by pos", (key,)).fetchall():
        if req and answer_for(c, me, key, comp, field, label, kind)[0] is None:
            missing.append(label)
    return missing


def cmd_status(a):
    c, me = db(), load_me(a.test)
    jobs = c.execute("select key, company, title, band, deadline, state from jobs order by (deadline = ''), deadline, score desc").fetchall()
    ready = 0
    for key, comp, title, band, dl, state in jobs:
        if state != "read":
            continue
        miss = readiness(c, me, key, comp)
        ready += not miss
        if a.verbose or not miss:
            print(f"{'READY ' if not miss else 'needs ' + str(len(miss)):9} {dl or '-':10} {band:8} {key:45} {comp} - {title}")
    states = dict(c.execute("select state, count(*) from jobs group by 1").fetchall())
    print(f"Summary: {states.get('read', 0)} forms read, {ready} ready to fill, {states.get('gone', 0)} taken down, {states.get('error', 0)} errors"
          f", {states.get('browser', 0)} still to read in the browser (extract --browser, or the first fill).")
    plats = c.execute("select platform, state, count(*) from jobs group by 1, 2 order by 1").fetchall()
    if a.verbose:
        for pl, st, n in plats:
            print(f"   {pl:20} {st:8} {n}")


# ---------------------------------------------------------------- filler (unified engine: fillers/engine.py)
def fill_job(
    key=None,
    cdp=CDP,
    watch=True,
    test=False,
    cont=False,
    create_account=False,
    wait=600,
    max_pages=15,
    me=None,
    screenshot=None,
    url=None,
    platform=None,
    page=None,
    browser_context=None,
    include_cover=True,
):
    """Fills a job application form using the unified engine.

    Returns:
        FillResult dict:
          status: ready_to_submit | needs_you | closed | stuck | error
          reason: plain text reason
          page: 1-based page reached
          filled: list of dicts {question, field, value, source, page}
          left: list of dicts {question, field, req, why, page}
          stats: dict(filled=int, left=int, req_left=int)
          screenshot: path or ""
          cv: tailored CV description
          letter: cover letter action description
          run_at: ISO timestamp
    """
    import cv_render
    import fillers
    from fillers import engine
    from playwright.sync_api import sync_playwright

    c = db()
    if me is None:
        me = load_me(test)

    if url:
        key = key or ""
        plat = platform or platform_of(url)
        comp = ""
        title = ""
        mod_for_url = fillers.get(plat)
        form_url = mod_for_url.form_url(url) if hasattr(mod_for_url, "form_url") else url   # e.g. Lever needs .../apply
    else:
        if not key:
            raise ValueError("Must provide either key or url to fill_job.")
        row = c.execute("select form_url, company, title, platform from jobs where key=?", (key,)).fetchone()
        if not row:
            form_url, comp, title, plat = ensure_job(c, key)
        else:
            form_url, comp, title, plat = row

    mod = fillers.get(plat)
    run_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not mod:
        res = engine.FillResult({
            "status": "error",
            "reason": f"No filler for platform {plat!r} yet. Supported: " + ", ".join(fillers.supported()),
            "page": 1,
            "filled": [],
            "left": [],
            "stats": {"filled": 0, "left": 0, "req_left": 0},
            "screenshot": "",
            "cv": "None",
            "letter": "None",
            "run_at": run_at,
        })
        return res

    # 1. Tailored CV resolution
    tailored_cv = me.get("cv_file", "")
    cv_pages = 1
    cv_err = ""
    if key:
        try:
            import desk
            cv_res = desk.cv_build(key, pdf=True)
            tailored_cv = cv_res["pdf_path"]
            cv_pages = cv_res.get("pages", 1)
        except Exception as ex:
            cv_err = f"Failed to build tailored CV: {ex}"
            print(f"  !  {cv_err}")
    elif not tailored_cv:                  # a pasted link with no CV file of my own: the general CV from cv.json
        try:
            res_cv = cv_render.build("test:link", "")
            tailored_cv = res_cv["pdf_path"]
            cv_pages = res_cv.get("pages", 1)
        except Exception as ex:
            cv_err = f"Failed to build CV: {ex}"
            print(f"  !  {cv_err}")

    # 2. Cover letter resolution
    cov_need = "none"
    cov_why = ""
    cov_approved = False
    cov_text = ""
    cov_pdf = None
    if key:
        try:
            import cover_letter
            import desk
            cov_need, cov_why = cover_letter.cover_need(key)
            c_desk = desk.ddb()
            d = desk.drafts_for(c_desk, key)
            cov = d.get("cover")
            cov_text = cov["text"] if cov else ""
            cov_approved = cover_letter.is_letter_approved(c_desk, key, cov_text)
            c_desk.close()
            if cov_approved:
                try:
                    cov_pdf = cover_letter.letter_pdf(key)
                except Exception:
                    cov_pdf = None
        except Exception:
            pass

    if not include_cover:
        cov_need = "none"
        cov_why = "Cover letter excluded by option"
        cov_approved = False
        cov_text = ""
        cov_pdf = None

    class Opts:
        def __init__(self):
            self.watch = watch
            self.test = test
            self.cont = cont
            self.create_account = create_account
            self.wait = wait
            self.max_pages = max_pages
            self.screenshot = screenshot

    opts = Opts()

    ctx = {
        "c": c,
        "me": me,
        "key": key or "",
        "comp": comp,
        "mod": mod,
        "opts": opts,
        "test": test,
        "platform": mod.NAME,
        "tenant": engine.tenant_of(form_url),
        "tailored_cv": tailored_cv,
        "cv_pages": cv_pages,
        "cv_error": cv_err,
        "cover_need": cov_need,
        "cover_why": cov_why,
        "cover_approved": cov_approved,
        "cover_text": cov_text,
        "cover_pdf": cov_pdf,
        "run_at": run_at,
        "filled_items": [],
        "left_items": [],
    }

    if not key:                            # pasted link: work on a throwaway copy, so saved answers apply and nothing is written
        c = ctx["c"] = sqlite3.connect(":memory:")
        real = db()
        real.backup(c)
        real.close()

    def _execute_run(p_page):
        ctx["page"] = p_page
        p_page.set_default_timeout(8000)
        if hasattr(mod, "start") and not cont:
            mod.start(p_page, ctx)
        curr_page = ctx.get("page", p_page)
        return engine.run(curr_page, mod, ctx)

    if key and c:
        try:
            record_fill_run(
                c, key, run_at, "running", "Fill in progress...", 1,
                cv_err or (Path(tailored_cv).name if tailored_cv else ""),
                cv_pages, "", 0, 0, ""
            )
        except Exception:
            pass

    # When page is supplied directly (e.g. from tests or existing tab)
    if page is not None:
        return _execute_run(page)

    ensure_apply_chrome(cdp)
    with sync_playwright() as p:
        try:
            browser = p.chromium.connect_over_cdp(cdp)
        except Exception as ex:
            port_str = cdp.split(":")[-1] if ":" in cdp else cdp
            return engine.FillResult({
                "status": "error",
                "reason": f"Could not connect to the apply Chrome on port {port_str}: {str(ex).splitlines()[0][:200]}",
                "page": 1,
                "filled": [],
                "left": [],
                "stats": {"filled": 0, "left": 0, "req_left": 0},
                "screenshot": "",
                "cv": "None",
                "letter": "None",
                "run_at": run_at,
            })

        ctxb = browser.contexts[0] if browser.contexts else browser.new_context()
        active_page = None
        if cont:
            from urllib.parse import urlparse
            host = urlparse(form_url).hostname
            for pg in reversed(ctxb.pages):
                if urlparse(pg.url).hostname == host or (host and host.split(".", 1)[-1] in (pg.url or "")):
                    active_page = pg
                    break

        if active_page is None:
            active_page = open_tab(ctxb)
            resp = active_page.goto(form_url, wait_until="domcontentloaded", timeout=60000)
            if resp is not None and resp.status >= 400:
                back = re.sub(r"/(applications/new|application|apply/?)$", "", form_url.split("?")[0])
                if back != form_url.split("?")[0]:
                    active_page.goto(back, wait_until="domcontentloaded", timeout=60000)
            active_page.wait_for_timeout(2000)

        show_if_hidden(active_page)
        res = _execute_run(active_page)
        owns_browser = False   # we only connected to the user's own Chrome, so never close it

        # Tab management: tab stays open on needs_you when watch is off
        if owns_browser and not (not watch and res.get("status") in ("needs_you", "ready_to_submit", "stuck")):
            try:
                browser.close()
            except Exception:
                pass

        return res


def cmd_fill(a):
    key = a.job
    if not key and not a.url:
        sys.exit("Give a job key (SITE:JOB_ID) or a --url.")
    me = load_me(a.test)
    if a.me:
        me = {k: v for k, v in json.load(open(a.me)).items() if not k.startswith("_")}
    res = fill_job(
        key=key,
        cdp=a.cdp,
        watch=getattr(a, "watch", True),
        test=a.test,
        cont=a.cont,
        create_account=a.create_account,
        wait=a.wait,
        max_pages=a.max_pages,
        screenshot=a.screenshot,
        url=a.url,
        platform=a.platform,
        me=me,
    )
    print(res)
    print("NOT submitted: check every page and press Submit yourself when it is right.")
    if a.screenshot and res.get("screenshot"):
        print(f"Screenshot: {res['screenshot']}")


def best_option(ans, opts):
    """(option, exact?) - an exact match, else the single option meaning the same (dropdowns.py).
    Everything else is blank. No prefix matching, no containment matching.
    """
    if not ans or not opts:
        return None, False
    a = norm(ans)
    if not a:
        return None, False
    for o in opts:   # a phone-code list reads "United Kingdom +44": the name is what counts
        if norm(o) == a or norm(re.sub(r"\s*\+\d+$", "", str(o))) == a:
            return o, True
    return same_meaning(ans, opts), False


COUNTRY = {}


def gh_fill_one(page, field, kind, ans, opts):
    if kind == "file":
        if not os.path.exists(ans):
            print(f"  !  file not found: {ans}")
            return False
        page.locator(f"input[type=file][id='{field}']").first.set_input_files(ans)
        return True
    if kind == "multichoice":                    # a list of tick boxes, all with name=field
        done = 0
        for w in [s.strip() for s in str(ans).split(";") if s.strip()]:
            opt, exact = best_option(w, opts)
            if not opt:
                print(f"  !  {w!r} is not one of the ticks: {opts[:8]}")
                continue
            boxes = page.locator(f"input[type=checkbox][name='{field}']")
            for i in range(boxes.count()):
                b = boxes.nth(i)
                if norm(b.evaluate("e => (e.labels[0] || {}).innerText || ''")) == norm(opt):
                    b.check()
                    done += 1
                    if not exact:
                        print(f"  ?  ticked {opt!r} for your answer {w!r}: check it")
        return done > 0
    el = page.locator(f"[id='{field}']").first
    if kind == "location":
        el = page.locator("#candidate-location").first
    if el.count() == 0:
        print(f"  !  no box found for {field}")
        return False
    if kind == "location":                       # type the city, pick the suggestion in the right country
        el.click()
        el.fill(str(ans))
        page.wait_for_timeout(2000)
        country = norm(COUNTRY.get("value") or "united kingdom")
        opts_now = page.locator("[id^=react-select-candidate-location-option]")
        for i in range(opts_now.count()):
            t = opts_now.nth(i).inner_text()
            if country in norm(t) or norm(t).endswith(" uk"):
                opts_now.nth(i).click()
                page.wait_for_timeout(300)
                shown = el.evaluate("e => (e.closest('.select__control, [class*=control]') || e.parentElement).innerText || ''")
                if country in norm(shown):
                    print(f"     city chosen: {shown.strip()}")
                    return True
                break
        print(f"  !  no {COUNTRY.get('value')} suggestion for {ans!r}: left for you")
        el.fill("")
        return False
    if kind in ("text", "written"):
        el.fill(str(ans))
        return True
    opt, exact = best_option(ans, opts) if opts else (ans, True)
    if not opt:
        print(f"  !  {ans!r} is not one of the choices: {opts[:8]}")
        return False
    if el.evaluate("e => e.tagName.toLowerCase()") == "select":
        el.select_option(label=opt)
    else:                                        # searchable drop-down: type, then click the option with exactly that text
        el.click()
        el.fill(opt)
        page.wait_for_timeout(600)
        menu = page.locator("[id^=react-select][role=option]:visible, .select__option:visible")
        pick = None
        for i in range(menu.count()):
            if norm(menu.nth(i).inner_text()) == norm(opt):
                pick = menu.nth(i)
                break
        if pick is None:
            print(f"  !  {opt!r} not offered in the list on the page: left for you")
            el.fill("")
            el.press("Escape")
            return False
        pick.click()
    if not exact:
        print(f"  ?  chose {opt!r} for your answer {ans!r}: check it")
    return True


# ---------------------------------------------------------------- filler (every other platform: fillers/)
def source_job(site, jid, columns=("title", "company", "job_url", "apply_url")):
    """Those columns of the job from its source database, or blanks."""
    import sources
    path = None
    if site in sources.SOURCES:
        try:
            path = sources.db_path(site)
        except Exception:
            path = None
    if not path or not os.path.exists(path):
        cands = [p for p in (ROOT / site).glob("*.sqlite") if p.stat().st_size > 0]
        path = str(max(cands, key=lambda p: p.stat().st_size)) if cands else None
    if not path:
        return ("",) * len(columns)
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    q = f"select {', '.join(columns)} from jobs where "
    r = (c.execute(q + "source=? and job_id=?", (site, jid)).fetchone()     # the table's key: instant
         or c.execute(q + "job_id=?", (jid,)).fetchone())                   # a source stored under another name
    c.close()
    return tuple("" if x in (None, "_unknown_") else x for x in r) if r else ("",) * len(columns)


@functools.lru_cache(maxsize=4096)
def job_location(key):
    """The stored job's location, or '' when not known."""
    site, _, jid = (key or "").partition(":")
    if not jid or not re.fullmatch(r"\w+", site):
        return ""
    try:
        return source_job(site, jid, ("location",))[0] or ""
    except sqlite3.Error:
        return ""


def job_region(key):
    """places.region of the stored job's location; '' when the job or its location is not known.

    A job listed in several places counts as UK when one of them is the UK: that is the one applied for.
    """
    site, _, jid = (key or "").partition(":")
    if not jid or not re.fullmatch(r"\w+", site):
        return ""
    try:
        location = source_job(site, jid, ("location",))[0]
        return "uk" if "uk" in places.regions(location) else places.region(location)
    except sqlite3.Error:
        return ""


def ensure_job(c, key):
    """The jobs row for key; made from portals.sqlite + the relevance scores when extract has not read it yet."""
    row = c.execute("select form_url, company, title, platform from jobs where key=?", (key,)).fetchone()
    if row:
        return row
    site, jid = key.split(":", 1)
    purl, pplat = portal(site, jid)
    title = comp = band = ""
    score = 0
    try:
        S = sqlite3.connect(f"file:{ROOT / 'relevance' / 'scores.sqlite'}?mode=ro", uri=True)
        r = S.execute("select title, company, score, band from scores where site=? and job_id=?", (site, jid)).fetchone()
        if r:
            title, comp, score, band = r
    except Exception:
        pass
    if not purl:
        for s2, j2, ju, au, cd, t, cp, sc, bd in candidate_jobs([band or "Strong", "Possible", "Strong"], (site, jid)):
            pplat, purl = job_platform(s2, j2, ju, au)
            break
    if not purl:    # opened from a job finder and not in the scores: use the advert's own link
        t2, cp2, ju, au = source_job(site, jid)
        title, comp = title or t2, comp or cp2
        pplat, purl = job_platform(site, jid, ju, au)
    if not purl:
        sys.exit(f"{key}: no link found for this job.")
    import fillers
    mod = fillers.get(pplat)
    form = getattr(mod, "form_url", lambda u: u)(purl) if mod else purl
    c.execute("insert or replace into jobs values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (key, site, jid, getattr(mod, "NAME", pplat), form, title, comp, score, band, "", "browser",
               datetime.now().isoformat(timespec="seconds")))
    c.commit()
    return form, comp, title, getattr(mod, "NAME", pplat)


def fill_other(a, c, me, row):
    import fillers
    from fillers import engine
    from playwright.sync_api import sync_playwright
    if a.url:
        key, url, comp, title, plat = None, a.url, "", "", a.platform or platform_of(a.url)
    else:
        key = a.job
        url, comp, title, plat = row or ensure_job(c, key)
    if plat == "Greenhouse":
        sys.exit(f"{key} has not been read yet: run  apply.py extract --job {key}")
    mod = fillers.get(plat)
    if not mod:
        sys.exit(f"No filler for platform {plat!r} yet. Fillers: Greenhouse, " + ", ".join(fillers.supported()))
    if key:
        state = c.execute("select state from jobs where key=?", (key,)).fetchone()
        if state and state[0] == "gone":
            print("Note: when this job was last read it had been taken down. Trying anyway.")
    print(f"Filling {comp or '(link)'} - {title or url} ({mod.NAME}){'  [TEST: fake applicant, nothing is sent]' if a.test else ''}\n{url}")
    with sync_playwright() as p:
        ctxb = connect_chrome(p, a.cdp).contexts[0]
        page = None
        if a.cont:
            from urllib.parse import urlparse
            host = urlparse(url).hostname
            for pg in reversed(ctxb.pages):
                if urlparse(pg.url).hostname == host or (host and host.split(".", 1)[-1] in (pg.url or "")):
                    page = pg
                    break
            if page is None:
                print("No open tab for this site: opening the form again.")
        if page is None:
            page = open_tab(ctxb)
            resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
            if resp is not None and resp.status >= 400:
                print(f"  !  the page answered HTTP {resp.status}")
                back = re.sub(r"/(applications/new|application|apply/?)$", "", url.split("?")[0])
                if back != url.split("?")[0]:
                    print(f"     trying the job page instead: {back}")
                    page.goto(back, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
        show_if_hidden(page)
        page.set_default_timeout(8000)
        ctx = {"c": c, "me": me, "key": key or "", "comp": comp, "mod": mod, "opts": a, "test": a.test, "page": page,
               "platform": mod.NAME, "tenant": engine.tenant_of(url)}
        if not key:
            c = ctx["c"] = sqlite3.connect(":memory:")          # a bare link: questions are not recorded
            c.executescript("CREATE TABLE questions(key, pos, field, label, kind, required, options, word_limit, PRIMARY KEY(key, field));"
                            "CREATE TABLE jobs(key, read_at, state); CREATE TABLE answers(scope, qtext, answer, saved_at);")
            real = db()
            for r in real.execute("select scope, qtext, answer, saved_at from answers"):
                c.execute("insert into answers values(?,?,?,?)", r)
        if hasattr(mod, "start") and not a.cont:
            mod.start(page, ctx)
        page = ctx.get("page", page)
        result = engine.run(page, mod, ctx)
        print(result)
        print("NOT submitted: the form is open in the apply Chrome. Check every page and press Submit yourself.")
        if a.screenshot:
            page.screenshot(path=a.screenshot, full_page=True)
            print(f"Screenshot: {a.screenshot}")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("--bands", nargs="+", default=["Strong", "Possible"])
    e.add_argument("--limit", type=int, default=0)
    e.add_argument("--job")
    e.add_argument("--delay", type=float, default=0.5)
    e.add_argument("--refresh", action="store_true", help="read again even if already read")
    e.add_argument("--platforms", nargs="+", help="only these platforms (e.g. Workday Ashby)")
    e.add_argument("--greenhouse-only", action="store_true", help="the old behaviour: Greenhouse jobs only")
    e.add_argument("--browser", action="store_true", help="read 'browser' public forms in the apply Chrome (page 1, types nothing)")
    e.add_argument("--cdp", default=CDP)
    for name in ("todo", "status"):
        s = sub.add_parser(name)
        s.add_argument("--test", action="store_true", help="use the fake applicant.test.json")
        s.add_argument("--verbose", "-v", action="store_true")
    i = sub.add_parser("import")
    i.add_argument("file", nargs="?")
    f = sub.add_parser("fill")
    f.add_argument("job", nargs="?")
    f.add_argument("--test", action="store_true", help="use the fake applicant.test.json; never signs in, never presses Next")
    f.add_argument("--screenshot")
    f.add_argument("--cdp", default=CDP, help="Chrome to fill in (default: the apply Chrome on port 9224)")
    f.add_argument("--continue", dest="cont", action="store_true", help="carry on in the tab already open for this site")
    f.add_argument("--create-account", action="store_true", help="allowed to create an account with your details (password -> Keychain)")
    f.add_argument("--wait", type=int, default=600, help="seconds to wait for you at a sign-in / email-code step (default 600)")
    f.add_argument("--max-pages", type=int, default=15)
    f.add_argument("--no-watch", dest="watch", action="store_false",
                   help="on a page whose only button is Submit-like, stop instead of waiting for you to press it")
    f.add_argument("--url", help="fill this form link instead of a stored job")
    f.add_argument("--platform", help="with --url: the platform name (default: guessed from the link)")
    f.add_argument("--me", help="another applicant file (e.g. a test copy)")
    a = ap.parse_args()
    {"extract": cmd_extract, "todo": cmd_todo, "import": cmd_import, "status": cmd_status, "fill": cmd_fill}[a.cmd](a)


if __name__ == "__main__":
    main()
