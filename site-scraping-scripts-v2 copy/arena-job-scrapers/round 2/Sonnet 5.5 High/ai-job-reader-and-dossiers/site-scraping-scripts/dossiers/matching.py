"""Employer Dossiers: name handling and Companies House matching.

The big rule: a wrong company record is worse than none. A record is only shown as "matched"
when the name matches exactly (after Ltd/PLC/punctuation are ignored) AND exactly one active
company has that name AND the employer does not look like a public body, charity or foreign firm.
Everything else is only offered as a suggestion for you to confirm.

Companies House is only ever searched by exact key, or by a key range (which uses the index).
It is never scanned. Every query has a time limit.
"""
import re

import jobcore as jc
from jobcore import key

CH_URL = "https://find-and-update.company-information.service.gov.uk/company/"
GENERIC = ("group", "holdings", "holding", "international", "global")
CH_COLS = "name, number, status, category, sic1, sic2, sic3, sic4, post_town, \"key\""

PUBLIC_WORDS = {"nhs", "council", "borough", "ministry", "department", "dept", "hmrc", "parliament", "commission",
                "authority", "university", "universities", "college", "school", "academy", "hospital", "hospitals",
                "police", "embassy", "government", "nato", "oecd", "imf", "eu", "european", "un", "ebrd", "eib"}
PUBLIC_PHRASES = ("bank of england", "home office", "cabinet office", "world bank", "united nations", "house of commons",
                  "house of lords", "foreign commonwealth", "civil service", "metropolitan police", "hm treasury", "hm government")
CHARITY_WORDS = {"charity", "foundation", "institute", "society", "association", "federation", "trust"}
FOREIGN_WORDS = {"gmbh", "ag", "sa", "srl", "bv", "nv", "ab", "oy", "spa", "pty", "kk", "inc", "corp", "corporation", "llc"}
KIND_MSG = {"public body": "This looks like a government, NHS, university or international body. Many of these are not companies at all, so I have not picked a record automatically.",
            "charity or non-profit": "This looks like a charity, think tank or non-profit. Many are registered with the Charity Commission, not Companies House, so I have not picked a record automatically.",
            "foreign or overseas firm": "This looks like a firm based outside the UK. Any UK company would be a separate subsidiary, so I have not picked a record automatically."}

SIC_GROUPS = [(1, 3, "Agriculture"), (5, 9, "Mining"), (10, 33, "Manufacturing"), (35, 39, "Energy & utilities"),
              (41, 43, "Construction"), (45, 47, "Retail & wholesale"), (49, 53, "Transport"), (55, 56, "Hospitality"),
              (58, 63, "Technology & media"), (64, 66, "Finance & insurance"), (68, 68, "Real estate"),
              (69, 71, "Professional services"), (72, 72, "Research"), (73, 75, "Professional services"),
              (77, 82, "Business support"), (84, 84, "Public administration"), (85, 85, "Education"),
              (86, 88, "Health & social care"), (90, 93, "Arts & recreation"), (94, 94, "Membership organisations"),
              (96, 96, "Other services"), (97, 98, "Households"), (99, 99, "International bodies")]
GROUP_WORDS = {"Finance & insurance": ["financ", "bank", "invest", "insur", "asset", "wealth", "fintech"],
               "Public administration": ["public", "government", "civil", "polic", "parliament", "politic"],
               "Professional services": ["consult", "legal", "law", "audit", "account", "advis", "profession"],
               "Education": ["educat", "universit", "academ"], "Research": ["research"],
               "Technology & media": ["tech", "software", "data", "media"],
               "Membership organisations": ["polic", "politic", "think", "charit", "non-profit", "ngo", "campaign"],
               "International bodies": ["intern"], "Health & social care": ["health", "nhs", "care"]}


def variant_keys(ekey):
    """Name variants treated as the same employer by default (never loose matching)."""
    words = ekey.split(" ")
    out = [ekey]
    if len(words) > 1 and words[-1] in GENERIC:
        out.append(" ".join(words[:-1]))
    else:
        out += [ekey + " " + g for g in GENERIC]
    return list(dict.fromkeys(out))


def employer_kind(name):
    low = re.sub(r"[^a-z0-9 ]+", " ", (name or "").lower().replace("&", " and "))
    toks, k = set(low.split()), key(name)
    if any(p in k for p in PUBLIC_PHRASES) or toks & PUBLIC_WORDS:
        return "public body"
    if toks & CHARITY_WORDS:
        return "charity or non-profit"
    if toks & FOREIGN_WORDS:
        return "foreign or overseas firm"
    return ""


def sic_codes(r):
    return [x for x in (r.get("sic1"), r.get("sic2"), r.get("sic3"), r.get("sic4")) if x and x.strip() and x != "None Supplied"]


def sic_group(text):
    m = re.match(r"\s*(\d{2})", text or "")
    if not m:
        return ""
    if (text or "").strip().startswith("99999"):
        return "Dormant"
    d = int(m.group(1))
    for lo, hi, g in SIC_GROUPS:
        if lo <= d <= hi:
            return g
    return "Other"


def labels_agree(label, group):
    """True / False / None (cannot tell) - does a sector label of yours fit a SIC group?"""
    low = (label or "").lower()
    if not low or not group or group == "Dormant":
        return None
    hits = {g for g, words in GROUP_WORDS.items() if any(w in low for w in words)}
    return None if not hits else (group in hits)


# ---------------------------------------------------------- Companies House
def ch_by_key(con, k, limit=60):
    return jc.rows(con, f"SELECT {CH_COLS} FROM companies WHERE \"key\"=? LIMIT ?", (k, limit))


def ch_prefix(con, k, limit=80):
    return jc.rows(con, f"SELECT {CH_COLS} FROM companies WHERE \"key\">=? AND \"key\"<? LIMIT ?", (k + " ", k + "!", limit))


def record(r):
    return {"name": r["name"], "number": r["number"], "status": r["status"], "category": r["category"],
            "sic": sic_codes(r), "town": (r.get("post_town") or "").title(), "key": r["key"], "url": CH_URL + r["number"]}


def ch_search(con, q):
    k = key(q)
    if not k:
        return []
    seen, out = set(), []
    for r in ch_by_key(con, k, 40) + ch_prefix(con, k, 40):
        if r["number"] not in seen:
            seen.add(r["number"])
            out.append(record(r))
    return out


def ch_confirm(con, ckey, number):
    """The record with this number, but only if it really is among the rows for this key."""
    for r in ch_by_key(con, ckey, 200):
        if r["number"] == number:
            return record(r)
    return None


def score_candidate(r, ek, ctx):
    exact = r["key"] == ek
    s, why = 0, []
    if exact:
        s += 60
        why.append("The name matches exactly once Ltd, Limited, PLC, capitals and punctuation are ignored.")
    else:
        s += 15
        why.append(f"Its name is longer than the employer's (\"{r['name'].title()}\"), so it may be a different company.")
    st = (r.get("status") or "").strip()
    active = st.lower() == "active"
    if active:
        s += 25
        why.append("The company is active.")
    elif st.lower().startswith("active"):
        s += 5
        why.append(f"Status is \"{st}\".")
    else:
        s -= 40
        why.append(f"Status is \"{st or 'unknown'}\": not an active company.")
    town = (r.get("post_town") or "").strip().lower()
    town_hit = len(town) > 2 and town in ctx.get("places", "")
    if town_hit:
        s += 8
        why.append(f"Its registered town ({town.title()}) appears in the places where it advertises.")
    sics, agree = sic_codes(r), None
    if sics:
        g = sic_group(sics[0])
        agree = labels_agree(ctx.get("top_label", ""), g)
        if agree is True:
            s += 6
            why.append(f"Its industry code ({sics[0]}) fits your sector label \"{ctx.get('top_label')}\".")
        elif agree is False:
            s -= 6
            why.append(f"Its industry code ({sics[0]}) does not fit your sector label \"{ctx.get('top_label')}\". Your label may be wrong, or this may be the wrong company.")
        if sics[0].startswith("99999"):
            s -= 10
            why.append("It is registered as dormant.")
    rec = record(r)
    rec.update({"score": s, "why": why, "exact": exact, "active": active, "town_hit": town_hit, "agree": agree})
    return rec


def match_company(con, name, ctx):
    ek, kind = key(name), employer_kind(name)
    out = {"kind": kind, "decision": "none", "confidence": "", "record": None, "reasons": [], "alternatives": []}
    if not ek:
        out["reasons"] = ["There is no usable name to look up."]
        return out
    seen, scored = set(), []
    for r in ch_by_key(con, ek) + [x for x in ch_prefix(con, ek) if x["key"] != ek][:40]:
        if r["number"] in seen:
            continue
        seen.add(r["number"])
        scored.append(score_candidate(r, ek, ctx))
    scored.sort(key=lambda c: -c["score"])
    if not scored:
        out["reasons"] = ["No company in the Companies House file has this name once Ltd, Limited, PLC and punctuation are ignored. That is normal for public bodies, charities and foreign firms."]
        return out
    actives = [c for c in scored if c["exact"] and c["active"]]
    chosen = None
    out["decision"] = "possible"
    if kind:
        out["reasons"] = [KIND_MSG[kind], "These are the closest names. Pick one only if you are sure."]
    elif len(actives) > 1:
        out["reasons"] = [f"{len(actives)} active companies share this name, so I cannot tell which one is the employer. Choose one, or say none."]
    elif len(actives) == 1:
        chosen = actives[0]
        out["decision"] = "matched"
        conf = "high" if (len(ek) >= 6 or chosen["town_hit"]) else "medium"
        if chosen["agree"] is False:
            conf = "medium"
        out["confidence"] = conf
        out["reasons"] = chosen["why"] + ([] if conf == "high" else ["Confidence is only medium: please check it is the right company."]) \
            + ["No other active company has this exact name."]
    elif any(c["exact"] for c in scored):
        out["reasons"] = ["The only companies with this exact name are not active. I have not picked one."]
    else:
        out["reasons"] = ["No company has exactly this name. These have longer names, so they may be different companies."]
    out["record"] = chosen
    out["alternatives"] = [c for c in scored if c is not chosen][:12]
    return out


# ------------------------------------------------------- adverts: text helpers
def parse_salary(text):
    """(low, high) in pounds a year when the text has plain annual figures, else None. Hourly/daily rates are ignored."""
    t = (text or "").lower().replace(",", "")
    vals = []
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(k)?", t):
        v = float(m.group(1)) * (1000 if m.group(2) else 1)
        if 10000 <= v <= 500000:
            vals.append(v)
    return (min(vals), max(vals)) if vals else None


def role_key(title):
    t = re.sub(r"<[^>]*>|\([^)]*\)", " ", (title or "").lower())
    return " ".join(re.findall(r"[a-z0-9]+", t)[:6])


def place_of(loc):
    return re.split(r"[,;/|]", loc or "")[0].strip()
