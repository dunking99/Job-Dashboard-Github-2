#!/usr/bin/env python3
"""GradFind.co.uk connector for the existing job-finder dashboard.

Requires Python 3.10+, requests and beautifulsoup4. Uses ../common.py and
../gov_common.py unchanged. The site exposes HTML search/list pages, not a
public bulk jobs API; see NOTES.md for the observed coverage limitation.
"""
from __future__ import annotations

import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup

PARENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PARENT))

import common  # noqa: E402
import gov_common as gov  # noqa: E402

BASE = "https://gradfind.co.uk"
SOURCE = "gradfind"
LABEL = "GradFind"
FOLDER = Path(__file__).resolve().parent
PROBE_START_ID = 31000
PROBE_MARGIN = 100
DETAIL_RE = re.compile(r"^/jobs/(\d+)/?$")
LIST_FILTER_KEYS = {
    "sector", "job_type", "location", "salary_min", "sort", "remote_hybrid",
    "direct_only", "closing_soon", "visa_sponsor", "open_to_international",
}
SITE_TYPE_LABELS = {
    "Graduate", "Graduate Scheme", "Internship", "Trainee", "Entry Level", "Associate",
}


def clean_field(value):
    return gov.txt(value) if value is not None else common.UNK


def absolute_url(href, base=BASE):
    if not href:
        return common.UNK
    return urljoin(base, href)


def known_value(value):
    return value not in (None, "", common.UNK)


def parse_iso(value):
    if not value:
        return common.UNK
    return gov.iso(value)


def parse_date_from_text(value):
    """Parse dates embedded in site labels such as 'Posted 8 Dec 2026'."""
    if not value:
        return common.UNK
    direct = gov.iso(value)
    if direct != common.UNK:
        return direct
    patterns = (
        r"\b\d{4}-\d{2}-\d{2}\b",
        r"\b\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s*,?\s+\d{4}\b",
        r"\b[A-Za-z]+\s+\d{1,2},?\s+\d{4}\b",
        r"\b\d{1,2}/\d{1,2}/\d{4}\b",
    )
    for pattern in patterns:
        match = re.search(pattern, str(value), re.I)
        if match:
            parsed = gov.iso(match.group(0))
            if parsed != common.UNK:
                return parsed
    return common.UNK


def parse_salary(value):
    value = clean_field(value)
    if value == common.UNK:
        return common.UNK
    if re.fullmatch(r"(?i)(?:salary\s+)?(?:not disclosed|not specified|undisclosed)", value.strip()):
        return common.UNK
    return value


def read_jsonld(soup):
    """Return the JobPosting JSON-LD dict, when the detail page supplies one."""
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.string or tag.get_text())
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and item.get("@type") == "JobPosting":
                    return item
        if isinstance(data, dict):
            if data.get("@type") == "JobPosting":
                return data
            for item in data.get("@graph", []):
                if isinstance(item, dict) and item.get("@type") == "JobPosting":
                    return item
    return {}


def type_labels_from_card(card):
    values = []
    for node in card.select(".row-facts span, .job-facts span, .tag-type"):
        value = gov.txt(node.get_text(" ", strip=True))
        if value != common.UNK and (value in SITE_TYPE_LABELS or "graduate" in value.lower()
                                    or "intern" in value.lower() or "trainee" in value.lower()
                                    or "entry level" in value.lower()):
            if value not in values:
                values.append(value)
    return values


def parse_card(card, page_url, source_label):
    href = card.get("href", "")
    absolute = absolute_url(href, page_url)
    match = DETAIL_RE.match(urlparse(absolute).path)
    jid = card.get("data-job-id") or (match.group(1) if match else None)
    if not jid:
        return None

    title_node = card.select_one(".job-title, h3, h2")
    company_node = card.select_one(".company-name, .top-pick-company, .job-company")
    salary_node = card.select_one(".row-salary, .job-salary, .salary")
    location = card.get("data-location")
    if not location:
        facts = card.select(".row-facts span")
        location = facts[-1].get_text(" ", strip=True) if facts else None
    title = clean_field(title_node.get_text(" ", strip=True) if title_node else None)
    company = clean_field(company_node.get_text(" ", strip=True) if company_node else None)
    salary = parse_salary(salary_node.get_text(" ", strip=True) if salary_node else None)

    # Cards occasionally show a date/deadline explicitly. Do not treat "Found" or
    # "Verified" timestamps as the employer's posted or closing dates.
    card_text = card.get_text("\n", strip=True)
    closing_date = common.UNK
    deadline_text = common.UNK
    match_deadline = re.search(
        r"(?im)(?:closing\s*date|deadline|apply\s*by|applications?\s*close(?:s)?)[\s:–-]*([^\n]{1,100})",
        card_text,
    )
    if match_deadline:
        deadline_text = gov.txt(match_deadline.group(0))
        closing_date = parse_date_from_text(match_deadline.group(0))

    facts = [gov.txt(x.get_text(" ", strip=True)) for x in card.select(".row-facts span")]
    return {
        "job_id": str(jid), "title": title, "company": company,
        "location": clean_field(location), "salary": salary,
        "description": common.UNK, "posted_date": common.UNK,
        "closing_date": closing_date, "job_url": absolute,
        "apply_url": absolute, "raw_record": {
            "job_types": type_labels_from_card(card),
            "sectors": [], "contract": common.UNK, "country": common.UNK,
            "deadline_text": deadline_text,
            "list_facts": facts, "list_badges": [gov.txt(x.get_text(" ", strip=True)) for x in card.select(".job-tags span")],
            "listed_from": [source_label],
        },
    }


def fetch_full_description(http, soup, job_url, fallback):
    """Follow GradFind's explicit full-description link when it points off-site."""
    target = None
    for link in soup.select("a[href]"):
        label = link.get_text(" ", strip=True).lower()
        if "full description" in label:
            target = absolute_url(link.get("href"), job_url)
            break
    if not target or urlparse(target).netloc.lower() in {"gradfind.co.uk", "www.gradfind.co.uk"}:
        return fallback, target or common.UNK, common.UNK
    try:
        response = http.get(target)
        common.count_call(run.conn, SOURCE)
        external = BeautifulSoup(response.text, "html.parser")
        external_schema = read_jsonld(external)
        candidate = common.UNK
        if external_schema.get("description"):
            candidate = gov.html_to_text(external_schema["description"])
        if candidate == common.UNK:
            for selector in (".adp-body", "[itemprop='description']", ".job-description",
                             "#job-description", "article"):
                node = external.select_one(selector)
                if node:
                    candidate = gov.html_to_text(str(node))
                    if candidate != common.UNK:
                        break
        if candidate == common.UNK:
            main = external.find("main")
            if main:
                candidate = gov.html_to_text(str(main))
        if candidate != common.UNK and len(candidate) > 100:
            return candidate, target, common.UNK
        return fallback, target, "External full-description page had no usable description"
    except Exception as exc:
        # An external ATS/aggregator failure is not a GradFind block. Preserve the
        # available GradFind text and expose the missing full text in raw_record.
        return fallback, target, f"{type(exc).__name__}: {exc}"


def parse_country(schema):
    locations = schema.get("jobLocation") or []
    if isinstance(locations, dict):
        locations = [locations]
    values = []
    for location in locations:
        if not isinstance(location, dict):
            continue
        address = location.get("address") or {}
        if isinstance(address, dict):
            country = address.get("addressCountry")
            if isinstance(country, dict):
                country = country.get("name") or country.get("@id")
            if country and str(country) not in values:
                values.append(str(country))
    return "; ".join(values) if values else common.UNK


def detail_record(http, job, response=None):
    if response is None:
        response = http.get(job["job_url"])
        common.count_call(run.conn, SOURCE)
    soup = BeautifulSoup(response.text, "html.parser")
    schema = read_jsonld(soup)
    title_node = soup.select_one("h1.detail-title") or soup.find("h1")
    company_node = soup.select_one(".detail-company")
    title = clean_field(title_node.get_text(" ", strip=True) if title_node else None)
    company = clean_field(company_node.get_text(" ", strip=True) if company_node else None)

    # The detail page's own labeled values are preferred over card summaries.
    stats = {}
    for box in soup.select(".detail-stat-box"):
        label_node = box.select_one(".detail-stat-label")
        value_node = box.select_one(".detail-stat-value")
        if label_node and value_node:
            stats[gov.txt(label_node.get_text(" ", strip=True)).lower()] = gov.txt(value_node.get_text(" ", strip=True))
    locations = []
    if known_value(stats.get("location")):
        locations.extend(x.strip() for x in stats["location"].split(";") if x.strip())
    if not locations:
        locations.extend(gov.txt(x.get_text(" ", strip=True)) for x in soup.select(".detail-tags .tag-location")
                         if gov.txt(x.get_text(" ", strip=True)) != common.UNK)
    if not locations and known_value(schema.get("jobLocation")):
        schema_locs = schema.get("jobLocation")
        if not isinstance(schema_locs, list):
            schema_locs = [schema_locs]
        for loc in schema_locs:
            if isinstance(loc, dict):
                addr = loc.get("address") or {}
                if isinstance(addr, dict):
                    bits = [addr.get("addressLocality"), addr.get("addressRegion")]
                    value = ", ".join(str(x) for x in bits if x)
                    if value and value not in locations:
                        locations.append(value)
    location = "; ".join(dict.fromkeys(locations)) if locations else common.UNK

    salary = parse_salary(stats.get("salary"))
    if not known_value(salary):
        salary = parse_salary(job.get("salary"))
    types = [gov.txt(x.get_text(" ", strip=True)) for x in soup.select(".detail-tags .tag-type")]
    types = list(dict.fromkeys(x for x in types if x != common.UNK))
    if not types:
        types = type_labels_from_card(BeautifulSoup("<div></div>", "html.parser").div)
        types = job.get("raw_record", {}).get("job_types", []) or types
    sectors = [gov.txt(x.get_text(" ", strip=True)) for x in soup.select(".detail-tags .tag-sector")]
    sectors = list(dict.fromkeys(x for x in sectors if x != common.UNK))
    description_node = soup.select_one(".detail-description")
    description = gov.html_to_text(str(description_node)) if description_node else common.UNK
    if description == common.UNK and schema.get("description"):
        description = gov.html_to_text(schema.get("description"))
    description, full_description_url, full_description_error = fetch_full_description(
        http, soup, job["job_url"], description
    )
    # An inaccessible external description is recorded in raw_record; it does not
    # make the GradFind listing run incomplete.

    posted_text = ""
    posted_node = soup.select_one(".detail-date-posted")
    if posted_node:
        posted_text = posted_node.get_text(" ", strip=True)
    posted_date = parse_date_from_text(schema.get("datePosted"))
    if posted_date == common.UNK:
        posted_date = parse_date_from_text(posted_text)

    closing_text = ""
    closing_date = parse_iso(schema.get("validThrough"))
    content_text = soup.select_one(".detail-body") or description_node or soup
    text = content_text.get_text("\n", strip=True)
    deadline_match = re.search(
        r"(?im)(?:closing\s*date|deadline|apply\s*by|applications?\s*close(?:s)?|rolling)[\s:–-]*([^\n]{0,100})",
        text,
    )
    if deadline_match:
        closing_text = gov.txt(deadline_match.group(0))
        if closing_date == common.UNK:
            closing_date = parse_date_from_text(deadline_match.group(0))

    apply_url = common.UNK
    for link in soup.select("a[href]"):
        text_label = link.get_text(" ", strip=True).lower()
        classes = " ".join(link.get("class", []))
        if "apply" in text_label or "btn-apply" in classes:
            candidate = absolute_url(link.get("href"), job["job_url"])
            if urlparse(candidate).netloc.lower() not in {"gradfind.co.uk", "www.gradfind.co.uk"}:
                apply_url = candidate
                break
    if apply_url == common.UNK:
        apply_url = job["job_url"]

    employment_type = schema.get("employmentType")
    if isinstance(employment_type, list):
        employment_type = "; ".join(str(x) for x in employment_type)
    contract = clean_field(employment_type)
    if contract == common.UNK:
        # Contract is only filled from an explicit employmentType on the site.
        contract = common.UNK

    merged_raw = dict(job.get("raw_record") or {})
    merged_raw.update({
        "job_types": types,
        "sectors": sectors,
        "contract": contract,
        "country": parse_country(schema),
        "deadline_text": closing_text if closing_text else merged_raw.get("deadline_text", common.UNK),
        "full_description_url": full_description_url,
        "full_description_error": full_description_error,
        "description_source": "external full-description page" if not known_value(full_description_error) and full_description_url != common.UNK else "GradFind detail page", 
        "schema_jobposting": schema,
    })
    return {
        "job_id": job["job_id"],
        "title": title if known_value(title) else job.get("title", common.UNK),
        "company": company if known_value(company) else job.get("company", common.UNK),
        "location": location if known_value(location) else job.get("location", common.UNK),
        "salary": salary if known_value(salary) else job.get("salary", common.UNK),
        "description": description,
        "posted_date": posted_date,
        "closing_date": closing_date,
        "job_url": job["job_url"], "apply_url": apply_url,
        "raw_record": merged_raw,
    }


def clean_query_url(url):
    """Canonicalize a listing URL while preserving query parameters."""
    p = urlparse(url)
    params = parse_qs(p.query, keep_blank_values=True)
    query = urlencode([(k, v) for k in sorted(params) for v in params[k]], doseq=True)
    return urlunparse(("https", "gradfind.co.uk", p.path or "/", "", query, ""))


def is_job_list_url(url):
    p = urlparse(url)
    if p.netloc and p.netloc.lower() not in {"gradfind.co.uk", "www.gradfind.co.uk"}:
        return False
    path = p.path.rstrip("/") or "/"
    if DETAIL_RE.match(path):
        return False
    return (path == "/" or path.startswith("/jobs/") or path.startswith("/graduate-jobs/")
            or path == "/graduate-schemes" or path == "/browse")


def page_count_from_text(soup):
    text = soup.get_text(" ", strip=True)
    m = re.search(r"Page\s+\d+\s+of\s+(\d+)", text, re.I)
    return int(m.group(1)) if m else 1


def collect_listings(http):
    """Collect publicly exposed cards, site filters, SEO landing pages and sitemap IDs.

    GradFind does not publish a documented feed/API. This intentionally combines
    the site's own search filters with sitemap and linked list pages, then compares
    unique IDs with the live counter instead of pretending partial discovery is full.
    """
    home = http.get(BASE + "/")
    common.count_call(run.conn, SOURCE)
    soup = BeautifulSoup(home.text, "html.parser")
    total = None
    count_node = soup.select_one("#live-roles-count")
    if count_node:
        raw_count = count_node.get("data-target") or count_node.get_text(" ", strip=True)
        m = re.search(r"[\d,]+", raw_count)
        if m:
            total = int(m.group(0).replace(",", ""))
    if total is None:
        m = re.search(r"([\d,]+)\s*live\s*roles", soup.get_text(" ", strip=True), re.I)
        if m:
            total = int(m.group(1).replace(",", ""))
    if total is None:
        raise ValueError("Could not read GradFind's live-role count from the home page")
    run.total(total)

    cards_by_id = {}
    queue = []
    queued = set()
    listing_errors = []

    def enqueue(url):
        url = clean_query_url(url)
        if is_job_list_url(url) and url not in queued:
            queued.add(url)
            queue.append(url)

    # Homepage plus its visible query filters, including exact option values.
    enqueue(BASE + "/")
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        p = urlparse(href)
        if p.path in ("", "/") and parse_qs(p.query):
            q = parse_qs(p.query)
            if set(q).intersection(LIST_FILTER_KEYS):
                enqueue(urljoin(BASE, href))
        if is_job_list_url(urljoin(BASE, href)):
            enqueue(urljoin(BASE, href))
    for select in soup.select("select[name]"):
        name = select.get("name")
        if name not in LIST_FILTER_KEYS:
            continue
        for option in select.select("option[value]"):
            value = option.get("value", "").strip()
            if value:
                enqueue(BASE + "/?" + urlencode({name: value}))

    # Sitemap is used as an additional public source; it contains both list routes
    # and a subset of individual job URLs (the latter do not prove total coverage).
    sitemap_ids = set()
    try:
        sitemap = http.get(BASE + "/sitemap.xml")
        common.count_call(run.conn, SOURCE)
        root = ET.fromstring(sitemap.content)
        for node in root.iter():
            if node.tag.rsplit("}", 1)[-1] != "loc" or not node.text:
                continue
            url = node.text.strip()
            p = urlparse(url)
            match = DETAIL_RE.match(p.path)
            if match:
                sitemap_ids.add(match.group(1))
            elif is_job_list_url(url):
                enqueue(url)
    except gov.Blocked:
        raise
    except Exception as exc:
        listing_errors.append(f"sitemap: {type(exc).__name__}: {exc}")

    # Crawl the page-2+ links linked from each list page. These pages are discovered
    # from the site's own rendered HTML, not guessed URL patterns.
    while queue:
        page_url = queue.pop(0)
        try:
            if page_url == clean_query_url(BASE + "/"):
                page_soup = soup
            else:
                response = http.get(page_url)
                common.count_call(run.conn, SOURCE)
                page_soup = BeautifulSoup(response.text, "html.parser")
            for card in page_soup.select("a.job-card, a.top-pick-card"):
                item = parse_card(card, page_url, page_url)
                if not item:
                    continue
                jid = item["job_id"]
                if jid not in cards_by_id:
                    cards_by_id[jid] = item
                else:
                    old = cards_by_id[jid]
                    old_sources = old["raw_record"].setdefault("listed_from", [])
                    if page_url not in old_sources:
                        old_sources.append(page_url)
                    for field in ("title", "company", "location", "salary", "closing_date"):
                        if not known_value(old.get(field)) and known_value(item.get(field)):
                            old[field] = item[field]
                    raw_types = item.get("raw_record", {}).get("job_types", [])
                    if raw_types:
                        old["raw_record"]["job_types"] = list(dict.fromkeys(
                            old["raw_record"].get("job_types", []) + raw_types))

            # Follow only same-site list URLs. Category/SEO pages can have page 2+.
            for a in page_soup.select('a[href*="page="]'):
                next_url = urljoin(page_url, a.get("href", ""))
                if is_job_list_url(next_url):
                    enqueue(next_url)
        except gov.Blocked:
            raise
        except Exception as exc:
            listing_errors.append(f"{page_url}: {type(exc).__name__}: {exc}")

    # Job URLs listed in the public sitemap may not have a card in the visible
    # search pages. Preserve them as listed jobs and hydrate new/missing records
    # from their own pages when processing below.
    for jid in sorted(sitemap_ids, key=lambda x: (int(x), x)):
        if jid not in cards_by_id:
            url = f"{BASE}/jobs/{jid}"
            cards_by_id[jid] = {
                "job_id": jid, "title": common.UNK, "company": common.UNK,
                "location": common.UNK, "salary": common.UNK,
                "description": common.UNK, "posted_date": common.UNK,
                "closing_date": common.UNK, "job_url": url, "apply_url": url,
                "raw_record": {"job_types": [], "sectors": [], "contract": common.UNK,
                               "country": common.UNK, "deadline_text": common.UNK,
                               "listed_from": [BASE + "/sitemap.xml"]},
            }

    return total, cards_by_id, listing_errors


def row_from_db(conn, jid):
    row = conn.execute(
        "SELECT job_id, title, company, location, salary, description, posted_date, closing_date, job_url, apply_url, raw_record "
        "FROM jobs WHERE source=? AND job_id=?", (SOURCE, str(jid))
    ).fetchone()
    if not row:
        return None
    columns = ("job_id", "title", "company", "location", "salary", "description", "posted_date",
               "closing_date", "job_url", "apply_url", "raw_record")
    result = dict(zip(columns, row))
    try:
        result["raw_record"] = json.loads(result["raw_record"] or "{}")
    except (json.JSONDecodeError, TypeError):
        result["raw_record"] = {}
    return result


def merge_job(old, new):
    """Use current known values, but never replace a stored value with _unknown_."""
    merged = dict(old or {})
    for field in ("job_id", "title", "company", "location", "salary", "description", "posted_date",
                  "closing_date", "job_url", "apply_url"):
        candidate = new.get(field, common.UNK)
        if known_value(candidate) or not known_value(merged.get(field)):
            merged[field] = candidate if candidate not in (None, "") else common.UNK
    prior_raw = old.get("raw_record", {}) if old else {}
    if isinstance(prior_raw, str):
        try:
            prior_raw = json.loads(prior_raw)
        except (json.JSONDecodeError, TypeError):
            prior_raw = {}
    fresh_raw = new.get("raw_record") or {}
    combined = dict(prior_raw or {})
    for key, value in fresh_raw.items():
        if isinstance(value, list):
            if value:
                if key == "listed_from":
                    combined[key] = list(dict.fromkeys((combined.get(key) or []) + value))
                elif key in ("job_types", "sectors"):
                    combined[key] = value
                else:
                    combined[key] = value
            elif key not in combined:
                combined[key] = []
        elif known_value(value):
            combined[key] = value
        elif key not in combined:
            combined[key] = common.UNK
    for key, default in (("job_types", []), ("sectors", []), ("contract", common.UNK),
                         ("country", common.UNK), ("deadline_text", common.UNK)):
        combined.setdefault(key, default)
    merged["raw_record"] = combined
    return merged


def row_changed(old, new):
    if not old:
        return True
    for field in ("title", "company", "location", "salary", "description", "posted_date", "closing_date",
                  "job_url", "apply_url"):
        if new.get(field) != old.get(field):
            return True
    return new.get("raw_record") != old.get("raw_record")


def ensure_probe_table(conn):
    """Persist dead numeric IDs so later runs need not request them again."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS gradfind_id_probe "
        "(job_id TEXT PRIMARY KEY, outcome TEXT NOT NULL, status_code INTEGER, checked_on TEXT NOT NULL)"
    )
    conn.commit()


newest_known = PROBE_START_ID  # highest job number known when this run's sweep began


def mark_gone(conn, jid, status_code):
    # A 404 above the newest job may be a number not used yet, so never remember it.
    if int(jid) >= newest_known:
        return
    conn.execute(
        "INSERT INTO gradfind_id_probe(job_id,outcome,status_code,checked_on) VALUES(?,?,?,?) "
        "ON CONFLICT(job_id) DO UPDATE SET outcome=excluded.outcome, "
        "status_code=excluded.status_code, checked_on=excluded.checked_on",
        (str(jid), "gone", status_code, date.today().isoformat()),
    )
    conn.commit()


def make_unknown_job(jid, source_label):
    url = f"{BASE}/jobs/{jid}"
    return {
        "job_id": str(jid), "title": common.UNK, "company": common.UNK,
        "location": common.UNK, "salary": common.UNK, "description": common.UNK,
        "posted_date": common.UNK, "closing_date": common.UNK,
        "job_url": url, "apply_url": url,
        "raw_record": {"job_types": [], "sectors": [], "contract": common.UNK,
                       "country": common.UNK, "deadline_text": common.UNK,
                       "listed_from": [source_label]},
    }


def is_live_detail_response(response):
    """A numeric URL is live only if it renders an actual GradFind job detail."""
    if response.status_code != 200:
        return False
    soup = BeautifulSoup(response.text, "html.parser")
    h1 = soup.select_one("h1.detail-title")
    if not h1:
        return False
    title = gov.txt(h1.get_text(" ", strip=True))
    return title != common.UNK and not re.search(r"(?i)expired|does not exist|not found", title)


def process_job(jid, current, of, response=None, verified_hidden=False):
    """Save/update a confirmed live job, preserving stored known values."""
    old = row_from_db(run.conn, jid)
    stored = run.known(jid)
    if verified_hidden and stored and known_value(old.get("description")) and not run.args.force:
        run.skip(old.get("title", common.UNK), old.get("company", common.UNK), of=of)
        return

    must_fetch = not stored or not old or not known_value(old.get("description")) or run.args.force
    current = dict(current)
    if must_fetch:
        try:
            current = detail_record(http, current, response=response)
        except gov.Blocked:
            raise
        except Exception as exc:
            run.fail(f"job {jid} detail", f"{type(exc).__name__}: {exc}")
    merged = merge_job(old, current)
    if stored and not row_changed(old, merged):
        run.skip(merged.get("title", common.UNK), merged.get("company", common.UNK), of=of)
    else:
        run.save(merged, refresh=stored, of=of)


def probe_numeric_id(http, jid, sitemap_job=None, of=None):
    """Check /jobs/<number>; return 'live', 'gone' or 'error'."""
    url = f"{BASE}/jobs/{jid}"
    try:
        response = http.get(url)
    except gov.Blocked:
        raise
    except Exception as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (404, 410):
            common.count_call(run.conn, SOURCE)
            mark_gone(run.conn, jid, status)
            return "gone"
        run.fail(f"ID probe {jid}", f"{type(exc).__name__}: {exc}")
        if run.known(jid):
            run.listed(jid)  # could not check it, so never hide it as closed
        return "error"

    common.count_call(run.conn, SOURCE)
    if not is_live_detail_response(response):
        mark_gone(run.conn, jid, response.status_code)
        return "gone"

    # A live page absent from the search/list pages still counts as listed for the
    # dashboard lifecycle table. Reuse this response for detail extraction.
    run.listed(jid)
    candidate = sitemap_job or make_unknown_job(jid, "numeric detail-page sweep")
    process_job(jid, candidate, of=of or run.site_total, response=response, verified_hidden=True)
    return "live"


def main():
    global run, http, newest_known
    parser = gov.base_args("Scrape live jobs from GradFind.co.uk", min_delay=0.5, default_delay=0.5)
    parser.add_argument("--details", action="store_true", help="accepted for dashboard compatibility; new and description-missing jobs always get details")
    args = parser.parse_args()

    run = gov.Run(SOURCE, LABEL, FOLDER, "gradfind.sqlite", "gradfind_jobs.csv", args)
    ensure_probe_table(run.conn)
    http = gov.Http(args.delay, min_delay=0.5, ua=gov.BROWSER_UA,
                    headers={"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"})
    try:
        site_total, jobs, list_errors = collect_listings(http)
        run.site_total = site_total
        for err in list_errors:
            run.fail("list discovery", err)

        # Sitemap-only URLs need validation through their job page. Cards from an
        # actual search/list result are already confirmed live by that list.
        listed_ids = set()
        sitemap_only = {}
        for jid, item in jobs.items():
            sources = item.get("raw_record", {}).get("listed_from", [])
            from_list = any(source != BASE + "/sitemap.xml" for source in sources)
            if from_list:
                listed_ids.add(str(jid))
            else:
                sitemap_only[str(jid)] = item

        ordered_list_ids = [str(jid) for jid in jobs if str(jid) in listed_ids]
        for jid in ordered_list_ids:
            run.listed(jid)
            run.conn.execute("DELETE FROM gradfind_id_probe WHERE job_id=?", (jid,))
        run.conn.commit()

        limit_active = bool(args.limit and args.limit > 0)
        selected_ids = ordered_list_ids[:args.limit] if limit_active else ordered_list_ids
        for jid in selected_ids:
            process_job(jid, jobs[jid], of=len(selected_ids) if limit_active else site_total)

        checked_numbers = 0
        probe_errors_before = run.failed
        if not limit_active:
            stored_ids = [str(r[0]) for r in run.conn.execute(
                "SELECT job_id FROM jobs WHERE source=?", (SOURCE,)
            )]
            numeric_ids = [int(x) for x in list(jobs) + stored_ids if str(x).isdigit()]
            highest = max(numeric_ids, default=PROBE_START_ID)
            end_id = highest + PROBE_MARGIN
            newest_known = highest
            gone_ids = {str(r[0]) for r in run.conn.execute(
                "SELECT job_id FROM gradfind_id_probe WHERE outcome='gone'"
            )}
            span = max(0, end_id - PROBE_START_ID + 1)
            print(f"Checking /jobs/<number> from {PROBE_START_ID} through {end_id}; "
                  f"cached gone IDs are skipped.", flush=True)

            def check_numeric(jid):
                nonlocal checked_numbers
                checked_numbers += 1
                if str(jid) in listed_ids:
                    return
                if str(jid) in gone_ids:
                    return
                result = probe_numeric_id(http, jid, sitemap_only.get(str(jid)), of=site_total)
                if result == "gone":
                    gone_ids.add(str(jid))

            for number in range(PROBE_START_ID, end_id + 1):
                check_numeric(number)
                if checked_numbers and checked_numbers % 100 == 0:
                    print(f"  ID sweep: checked {checked_numbers}/{span}; "
                          f"confirmed live jobs {len(set(run.order))}; "
                          f"cached gone IDs {len(gone_ids)}", flush=True)

            # Older sitemap URLs below the numeric scan start are validated too.
            for jid in sorted(sitemap_only, key=lambda x: int(x) if x.isdigit() else 0):
                if not jid.isdigit() or int(jid) >= PROBE_START_ID or jid in listed_ids:
                    continue
                if jid in gone_ids:
                    continue
                result = probe_numeric_id(http, jid, sitemap_only[jid], of=site_total)
                if result == "gone":
                    gone_ids.add(jid)

            probe_errors = run.failed - probe_errors_before
            print(f"ID sweep finished: checked {checked_numbers} sequence numbers "
                  f"({len(gone_ids)} known gone IDs retained); probe/detail failures: {probe_errors}.", flush=True)
        else:
            end_id = None

        live_count = len(set(run.order))
        # The home-page counter is not exact, so it is only a floor against a broken run.
        enough = live_count >= 0.8 * site_total
        complete = bool(not limit_active and not list_errors and enough)
        coverage_note = (
            f"Coverage check: confirmed {live_count} live job IDs; home-page counter says {site_total}."
            + ("" if enough else " Under 80% of the counter; this run is incomplete.")
        )
        if limit_active:
            coverage_note += f" --limit {args.limit} requested, so the run is intentionally partial; the numeric ID sweep was not run."
        elif end_id is not None:
            coverage_note += f" Numeric sequence checked from {PROBE_START_ID} through {end_id}; known 404/410 IDs were skipped from the saved gone-ID table."
        if list_errors:
            coverage_note += f" Listing source errors: {len(list_errors)}."
        if run.failed:
            coverage_note += f" Scrape/probe failures: {run.failed}."

        rc = run.finish(complete=complete, note=coverage_note)
        return rc if complete else 1
    except gov.Blocked as exc:
        rc = run.finish(complete=False, blocked=True, note=f"Blocked by GradFind: {exc}")
        return rc or 2
    except KeyboardInterrupt:
        rc = run.finish(complete=False, note="Interrupted by user; saved jobs and gone-ID checks remain in the database.")
        return rc or 1
    except Exception as exc:
        run.fail("scrape", f"{type(exc).__name__}: {exc}")
        rc = run.finish(complete=False, note="The scrape did not complete.")
        return rc or 1


if __name__ == "__main__":
    raise SystemExit(main())
