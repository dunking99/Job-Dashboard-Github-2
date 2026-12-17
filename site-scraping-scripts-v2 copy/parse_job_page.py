"""parse_job_page(html, url) -> dict. Pure function: NO web requests (fetching is fill_descriptions.py).

Order tried: JSON-LD JobPosting > meta tags (short) > visible text of the main description block.
A verification / CAPTCHA page returns method="blocked" and is never worked around.
Needs: pip install beautifulsoup4     Run `python parse_job_page.py` for the demo + self-test.
"""
import html as htmllib
import json
import re
from bs4 import BeautifulSoup

UNK = "_unknown_"
BLOCK_PHRASES = ["verify you are human", "captcha", "access denied", "unusual traffic", "just a moment",
                 "enable javascript and cookies", "checking your browser", "are you a robot", "security check",
                 "error 1015", "you have been blocked", "attention required"]
KEYS = ["title", "company", "location", "description", "posted_date", "closing_date", "salary",
        "employment_type", "apply_url", "method", "description_is_short", "notes"]


def _text(markup):
    """HTML (or plain text) -> text, keeping paragraph and list breaks as newlines."""
    if not markup:
        return ""
    s = htmllib.unescape(str(markup))
    if "<" in s:
        soup = BeautifulSoup(s, "html.parser")
        for br in soup.find_all("br"):
            br.replace_with("\n")
        for li in soup.find_all("li"):
            li.insert_before("\n- ")
        for p in soup.find_all(["p", "div", "h1", "h2", "h3", "h4", "ul", "ol", "tr"]):
            p.append("\n")
        s = soup.get_text()
    s = re.sub(r"[ \t\r\f\v\xa0]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r" *\n *", "\n", s)).strip()


def _date(v):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(v or ""))
    return m.group(0) if m else ""


def _walk(o):
    if isinstance(o, list):
        for x in o:
            yield from _walk(x)
    elif isinstance(o, dict):
        yield o
        for v in o.get("@graph", []) if isinstance(o.get("@graph"), list) else []:
            yield from _walk(v)


def _is_posting(o):
    t = o.get("@type")
    return t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t)


def _location(jl):
    out = []
    for loc in jl if isinstance(jl, list) else [jl]:
        a = loc.get("address", loc) if isinstance(loc, dict) else {}
        if isinstance(a, dict):
            bits = [a.get("addressLocality"), a.get("addressRegion"), a.get("addressCountry")]
            bits = [b.get("name") if isinstance(b, dict) else b for b in bits]
            t = ", ".join(str(b) for b in bits if b)
            if t:
                out.append(t)
        elif isinstance(a, str):
            out.append(a)
    return " | ".join(out)


def _salary(bs):
    if not isinstance(bs, dict):
        return ""
    v = bs.get("value", bs)
    if not isinstance(v, dict):
        return ""
    lo, hi, unit = v.get("minValue"), v.get("maxValue"), v.get("unitText") or ""
    cur = bs.get("currency") or v.get("currency") or ""
    one = v.get("value")
    amt = f"{lo}-{hi}" if lo is not None and hi is not None else str(lo or hi or one or "")
    return f"{cur} {amt} per {unit}".strip() if amt else ""


def is_blocked(html, soup=None):
    low = html.lower()
    plain = (soup.get_text(" ") if soup else re.sub(r"<[^>]+>", " ", html)).strip()
    hit = any(p in low for p in BLOCK_PHRASES)
    return hit and len(plain) < 1500


def parse_job_page(html, url=""):
    r = {k: UNK for k in KEYS}
    r.update(description_is_short=False, notes=[], method="none", posted_date="", closing_date="", apply_url=url or UNK)
    if not html or not html.strip():
        r["notes"].append("empty page")
        return r
    soup = BeautifulSoup(html, "html.parser")
    if is_blocked(html, soup):
        r.update(method="blocked", apply_url=UNK)
        r["notes"].append("verification/block page, not worked around")
        return r
    # 1. JSON-LD
    for sc in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(sc.string or sc.get_text() or "")
        except Exception:
            r["notes"].append("invalid JSON-LD skipped")
            continue
        for o in _walk(data):
            if not _is_posting(o):
                continue
            desc = _text(o.get("description"))
            if len(desc) < 150:
                continue
            org = o.get("hiringOrganization")
            r.update(method="json-ld", description=desc, title=_text(o.get("title")) or UNK,
                     company=(org.get("name") if isinstance(org, dict) else org) or UNK,
                     location=_location(o.get("jobLocation")) or UNK, posted_date=_date(o.get("datePosted")),
                     closing_date=_date(o.get("validThrough")), salary=_salary(o.get("baseSalary")) or UNK)
            et = o.get("employmentType")
            r["employment_type"] = (", ".join(et) if isinstance(et, list) else et) or UNK
            return r
    # 3 first (long text beats a short meta description)
    pat = re.compile(r"job-?description|jobdescription|job_description|description|posting|vacancy-?detail", re.I)
    for t in soup(["script", "style", "nav", "footer", "header", "noscript", "form", "aside"]):
        t.decompose()
    best = ""
    for el in soup.find_all(True, attrs={"id": pat}) + soup.find_all(True, class_=pat):
        txt = _text(str(el))
        if len(txt) > len(best):
            best = txt
    if len(best) < 150:
        for tag in ("main", "article"):
            el = soup.find(tag)
            if el and len(_text(str(el))) > len(best):
                best = _text(str(el))
    h1 = soup.find("h1")
    title = h1.get_text(" ", strip=True) if h1 else UNK
    if len(best) >= 150:
        r.update(method="visible-text", description=best, title=title)
        return r
    # 2. meta tags, short
    meta = soup.find("meta", property="og:description") or soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        r.update(method="meta", description=_text(meta["content"]), description_is_short=True, title=title)
        return r
    r["notes"].append("no description found")
    return r


def _selftest():
    ld = {"@context": "x", "@graph": [{"@type": "JobPosting", "title": "Analyst", "description": "<p>" + "Do things. " * 30 + "</p><ul><li>A</li><li>B &amp; C</li></ul>",
          "hiringOrganization": {"name": "Acme"}, "jobLocation": [{"address": {"addressLocality": "Leeds", "addressCountry": "GB"}}, {"address": {"addressLocality": "York"}}],
          "datePosted": "2026-10-01T09:00", "validThrough": "2026-12-01", "baseSalary": {"currency": "GBP", "value": {"minValue": 30000, "maxValue": 35000, "unitText": "YEAR"}},
          "employmentType": ["FULL_TIME"]}]}
    page = f'<html><head><script type="application/ld+json">{{bad json</script><script type="application/ld+json">{json.dumps(ld)}</script></head><body><h1>x</h1></body></html>'
    r = parse_job_page(page, "https://e.com/j/1")
    assert r["method"] == "json-ld" and r["company"] == "Acme" and r["title"] == "Analyst"
    assert r["location"] == "Leeds, GB | York" and r["posted_date"] == "2026-10-01" and r["closing_date"] == "2026-12-01"
    assert r["salary"] == "GBP 30000-35000 per YEAR" and "B & C" in r["description"] and "- A" in r["description"]
    assert "invalid JSON-LD skipped" in r["notes"] and r["employment_type"] == "FULL_TIME" and r["apply_url"] == "https://e.com/j/1"
    body = "We are hiring a thing. " * 20
    r = parse_job_page(f'<html><body><nav>menu</nav><div class="job-description"><p>{body}</p></div><footer>f</footer></body></html>')
    assert r["method"] == "visible-text" and "menu" not in r["description"] and not r["description_is_short"]
    r = parse_job_page('<html><head><meta name="description" content="Short blurb"></head><body><p>hi</p></body></html>')
    assert r["method"] == "meta" and r["description_is_short"] and r["description"] == "Short blurb"
    r = parse_job_page("<html><body><h1>Just a moment...</h1><p>Verify you are human</p></body></html>")
    assert r["method"] == "blocked" and r["description"] == UNK
    long_with_word = "<html><body><main>" + "Our captcha-free hiring process. " * 100 + "</main></body></html>"
    assert parse_job_page(long_with_word)["method"] != "blocked"
    assert parse_job_page("")["method"] == "none" and set(parse_job_page("")) == set(KEYS)
    assert parse_job_page("<html><body>x</body></html>")["method"] == "none"
    print("self-test passed (10 checks)")


if __name__ == "__main__":
    _selftest()
