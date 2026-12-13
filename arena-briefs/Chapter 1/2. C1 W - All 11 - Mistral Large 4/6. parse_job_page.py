"""
=====================================================================
PIECE 1.6  -  CHAPTER 1: FINDING
REQUIREMENT: From a SAVED job web page (HTML text), pull out the full description and details. It does NO web requests (fetching is piece 1.7).
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python parse_job_page.py --demo     |     python parse_job_page.py --selftest
Depends on: nothing. Library needed: beautifulsoup4  ->  pip install beautifulsoup4
=====================================================================
"""

import html as htmllib
import json
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

UNKNOWN = "_unknown_"

try:
    from bs4 import BeautifulSoup
    HAVE_BS4 = True
except ImportError:
    HAVE_BS4 = False
    print("NOTE: beautifulsoup4 is not installed. Install it with:  pip install beautifulsoup4")

# Phrases that mean the page is a block / verification page. If we see these,
# we STOP and report method="blocked". We never try to get around them.
BLOCK_PHRASES = ["verify you are human", "captcha", "access denied", "unusual traffic",
                 "enable javascript and cookies", "just a moment", "are you a robot",
                 "press & hold", "security check"]

# id/class substrings that usually hold the visible job description
VISIBLE_HINTS = ["job-description", "jobdescription", "description", "posting"]

RESULT_KEYS = ["title", "company", "location", "description", "posted_date",
               "closing_date", "salary", "employment_type", "apply_url",
               "method", "description_is_short", "notes"]


def _to_iso(s):
    """Convert a date-ish string to ISO YYYY-MM-DD when parseable, else ""."""
    if not s:
        return ""
    s = str(s).strip()
    m = re.search(r"\d{4}-\d{2}-\d{2}", s)
    if m:
        return m.group(0)
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d %B %Y"):
        try:
            return datetime.strptime(s[:19], fmt).date().isoformat()
        except ValueError:
            pass
    return ""


def _iter_json_objects(node):
    """Yield every JSON object, walking lists and @graph wrappers."""
    if isinstance(node, list):
        for x in node:
            yield from _iter_json_objects(x)
    elif isinstance(node, dict):
        yield node
        if "@graph" in node:
            yield from _iter_json_objects(node["@graph"])


def _html_to_text(h):
    """HTML fragment -> plain text, keeping paragraph/list breaks as newlines."""
    if not h:
        return ""
    if not HAVE_BS4:
        return htmllib.unescape(re.sub(r"<[^>]+>", "\n", h))
    soup = BeautifulSoup(h, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for p in soup.find_all(["p", "li", "div", "h1", "h2", "h3"]):
        p.append("\n")
    text = soup.get_text()
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _salary_from_jsonld(bs):
    """baseSalary -> readable string, e.g. '£30000 - £35000'."""
    try:
        v = bs.get("value") or {}
        cur = bs.get("currency") or ""
        sym = {"GBP": "£", "EUR": "€", "USD": "$"}.get(cur, (cur + " ") if cur else "")
        mn, mx = v.get("minValue"), v.get("maxValue")
        if mn is None and mx is None:
            return UNKNOWN
        if mn is not None and mx is not None and mn != mx:
            s = f"{sym}{mn} - {sym}{mx}"
        else:
            s = f"{sym}{mn if mn is not None else mx}"
        unit = (v.get("unitText") or "").upper()
        if unit and unit != "YEAR":
            s += f" per {unit.lower()}"
        return s
    except Exception:
        return UNKNOWN


def _location_from_jsonld(jl):
    """jobLocation (one or a list) -> 'City, Country; City, Country'."""
    if not jl:
        return UNKNOWN
    locs = jl if isinstance(jl, list) else [jl]
    out = []
    for loc in locs:
        addr = (loc or {}).get("address") or {}
        parts = [addr.get("addressLocality"), addr.get("addressRegion"),
                 addr.get("postalCode"), addr.get("addressCountry")]
        s = ", ".join(str(p) for p in parts if p)
        if s:
            out.append(s)
    return "; ".join(out) if out else UNKNOWN


def parse_job_page(html_text, url=""):
    """Extract what we can from one saved job page. Always returns ALL keys.
    Unknown text = _unknown_; unknown dates = "".
    If the page is a block/verification page: method="blocked", all _unknown_,
    and we do not try anything else."""
    result = {"title": UNKNOWN, "company": UNKNOWN, "location": UNKNOWN,
              "description": UNKNOWN, "posted_date": "", "closing_date": "",
              "salary": UNKNOWN, "employment_type": UNKNOWN, "apply_url": UNKNOWN,
              "method": "none", "description_is_short": False, "notes": []}
    if not HAVE_BS4:
        result["notes"].append("beautifulsoup4 not installed: pip install beautifulsoup4")
        return result
    soup = BeautifulSoup(html_text or "", "html.parser")
    plain = soup.get_text(" ", strip=True)
    low = plain.lower()
    # ---- blocked / verification page detection: stop here, never evade ----
    if any(p in low for p in BLOCK_PHRASES) or \
            (len(plain) < 400 and any(w in low for w in ("captcha", "verify", "robot"))):
        result["method"] = "blocked"
        result["notes"].append("page looks like a block/verification page; stopped, nothing extracted")
        return result

    # ---- 1) JSON-LD JobPosting ----
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except Exception:
            result["notes"].append("skipped one invalid JSON-LD block")
            continue
        for obj in _iter_json_objects(data):
            types = obj.get("@type")
            types = types if isinstance(types, list) else [types]
            if "JobPosting" not in types:
                continue
            desc = _html_to_text(obj.get("description") or "")
            if len(desc) >= 150:  # first method that gives a real description wins
                org = obj.get("hiringOrganization")
                result.update({
                    "title": str(obj.get("title") or UNKNOWN),
                    "description": desc,
                    "company": (org.get("name") or UNKNOWN) if isinstance(org, dict) else UNKNOWN,
                    "location": _location_from_jsonld(obj.get("jobLocation")),
                    "posted_date": _to_iso(obj.get("datePosted")),
                    "closing_date": _to_iso(obj.get("validThrough")),
                    "salary": _salary_from_jsonld(obj.get("baseSalary") or {}),
                    "employment_type": str(obj.get("employmentType") or UNKNOWN),
                    "method": "json-ld",
                })
                if obj.get("directApply") and url:
                    result["apply_url"] = url
                if obj.get("identifier"):
                    result["notes"].append(f"identifier: {obj['identifier']}")
                return result

    # ---- 2) visible text fallback (element whose id/class hints at the description) ----
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    candidate = None
    for el in soup.find_all(True):
        ident = (str(el.get("id") or "") + " " + " ".join(el.get("class") or [])).lower()
        if any(h in ident for h in VISIBLE_HINTS):
            candidate = el
            break
    if candidate is None:
        for name in ("main", "article"):
            candidate = soup.find(name)
            if candidate is not None:
                break
    if candidate is not None:
        text = re.sub(r"\n{3,}", "\n\n", candidate.get_text("\n", strip=True))
        if len(text) >= 150:
            result["description"] = text
            result["method"] = "visible-text"
            h1 = soup.find("h1")
            if h1:
                result["title"] = h1.get_text(strip=True)
            return result

    # ---- 3) meta tags as a last-resort SHORT description ----
    meta = soup.find("meta", property="og:description") or \
        soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        result["description"] = meta["content"].strip()
        result["method"] = "meta"
        result["description_is_short"] = True
        return result

    result["notes"].append("no description found")
    return result


# ------------------------------------------------------------------
# demo / selftest: write four small fake HTML pages to a temp folder
# ------------------------------------------------------------------
_JSONLD_PAGE = """<html><head>
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"JobPosting","title":"Graduate Analyst",
 "description":"<p>Work on deals. R&amp;D and more. %s</p>",
 "hiringOrganization":{"@type":"Organization","name":"Barclays Bank PLC"},
 "jobLocation":[
   {"@type":"Place","address":{"addressLocality":"London","addressCountry":"United Kingdom"}},
   {"@type":"Place","address":{"addressLocality":"Edinburgh","addressCountry":"United Kingdom"}}],
 "datePosted":"2026-01-05T09:30:00","validThrough":"2026-03-01","employmentType":"FULLTIME",
 "baseSalary":{"@type":"MonetaryAmount","currency":"GBP",
   "value":{"@type":"QuantitativeValue","minValue":30000,"maxValue":35000,"unitText":"YEAR"}},
 "directApply":true,"identifier":"GRAD-123"}
</script></head><body><h1>Graduate Analyst</h1></body></html>"""

_META_PAGE = """<html><head>
<meta property="og:description" content="Short blurb about the role at Acme.">
</head><body><p>tiny</p></body></html>"""

_VISIBLE_PAGE = """<html><head><title>x</title></head><body>
<h1>Data Engineer</h1>
<div id="job-description">%s</div>
</body></html>"""

_BLOCKED_PAGE = """<html><body><h1>Security check</h1>
<p>Please verify you are human. CAPTCHA required to continue.</p></body></html>"""

_BAD_JSONLD_PAGE = """<html><head>
<script type="application/ld+json">{this is not valid json</script>
<meta name="description" content="Fallback meta description for the role.">
</head><body><p>ok</p></body></html>"""


def _write_demo_pages(tmp):
    pages = {
        "jsonld.html": _JSONLD_PAGE % ("long detail. " * 40),
        "meta.html": _META_PAGE,
        "visible.html": _VISIBLE_PAGE % ("detail line. " * 40),
        "blocked.html": _BLOCKED_PAGE,
        "badjsonld.html": _BAD_JSONLD_PAGE,
    }
    for name, content in pages.items():
        (tmp / name).write_text(content, encoding="utf-8")
    return pages


def demo():
    print("=== PIECE 1.6 DEMO (parse_job_page.py) ===")
    tmp = Path(tempfile.mkdtemp(prefix="piece16_demo_"))
    pages = _write_demo_pages(tmp)
    for name in pages:
        html_text = (tmp / name).read_text(encoding="utf-8")
        r = parse_job_page(html_text, url="https://jobs.example.invalid/page")
        print(f"--- {name} ---")
        for k in RESULT_KEYS:
            v = r[k]
            if k == "description" and isinstance(v, str) and len(v) > 80:
                v = v[:80] + "..."
            print(f"  {k}: {v}")


def selftest():
    tmp = Path(tempfile.mkdtemp(prefix="piece16_test_"))
    pages = _write_demo_pages(tmp)
    # JSON-LD page
    r = parse_job_page((tmp / "jsonld.html").read_text(encoding="utf-8"), url="https://x/job")
    assert r["method"] == "json-ld"
    assert r["title"] == "Graduate Analyst"
    assert r["company"] == "Barclays Bank PLC"
    assert r["salary"] == "£30000 - £35000"           # unitText YEAR -> no suffix
    assert "London" in r["location"] and "Edinburgh" in r["location"]  # location list
    assert r["posted_date"] == "2026-01-05" and r["closing_date"] == "2026-03-01"
    assert r["employment_type"] == "FULLTIME"
    assert "R&D" in r["description"]                  # HTML entity decoded
    assert r["apply_url"] == "https://x/job"          # directApply + page url
    # meta-only page
    r = parse_job_page((tmp / "meta.html").read_text(encoding="utf-8"))
    assert r["method"] == "meta" and r["description_is_short"] is True
    # visible-text page
    r = parse_job_page((tmp / "visible.html").read_text(encoding="utf-8"))
    assert r["method"] == "visible-text" and len(r["description"]) >= 150
    assert r["title"] == "Data Engineer"
    # blocked page
    r = parse_job_page((tmp / "blocked.html").read_text(encoding="utf-8"))
    assert r["method"] == "blocked" and r["description"] == UNKNOWN
    # invalid JSON-LD is skipped, meta used instead
    r = parse_job_page((tmp / "badjsonld.html").read_text(encoding="utf-8"))
    assert r["method"] == "meta" and any("invalid JSON-LD" in n for n in r["notes"])
    # result always has all keys
    assert set(r.keys()) == set(RESULT_KEYS)
    # date helper
    assert _to_iso("2026-03-01T10:00:00") == "2026-03-01"
    assert _to_iso("not a date") == ""
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print("Run with:  python parse_job_page.py --demo   or   python parse_job_page.py --selftest")
        print("In real use another piece calls parse_job_page(saved_html, url).")
