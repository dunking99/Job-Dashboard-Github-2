#!/usr/bin/env python3
"""Scraper for five UK public employers (Senedd, NAO, GLA, Welsh Government, NICS)."""

from __future__ import annotations

import os
import re
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "policy_orgs"))
import runner, feeds  # noqa: E402

SENEDD_URL = "https://jobs.senedd.wales/"
NAO_URL = "https://www.nao.org.uk/about-us/jobs/current-vacancies/"
GLA_URL = "https://www.london.gov.uk/take-part/working-city-hall/current-vacancies"
WALES_URL = "https://cais.tal.net/vx/lang-en-GB/mobile-0/appcentre-ext/brand-7/candidate/jobboard/vacancy/3/adv/"
NICS_URL = "https://irecruit-ext.hrconnect.nigov.net/jobs/vacancies.aspx"

ORGS = [
    {"name": "Senedd", "platform": "senedd", "slug": SENEDD_URL},
    {"name": "National Audit Office", "platform": "nao", "slug": NAO_URL},
    {"name": "Greater London Authority", "platform": "gla", "slug": GLA_URL},
    {"name": "Welsh Government", "platform": "wales", "slug": WALES_URL},
    {"name": "Northern Ireland Civil Service", "platform": "nics", "slug": NICS_URL},
]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def clean_emails(text: str) -> str:
    if not text:
        return ""
    return EMAIL_RE.sub("[email removed]", text)


def parse_senedd(html: str, base_url: str = SENEDD_URL) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one("div.vacancy-list")
    if container is None:
        raise RuntimeError("Senedd: missing div.vacancy-list")

    jobs: list[dict] = []
    for panel in container.select("div.panel.panel-default"):
        v_div = panel.select_one("div[id^=v-]")
        if v_div is None:
            continue
        jid = v_div.get("id", "")[2:].strip()
        title_el = panel.select_one("h3.vacancy-job-title")
        title = title_el.get_text(" ", strip=True) if title_el else ""
        loc_el = panel.select_one("h3.vacancy-list-header-location")
        location = loc_el.get_text(" ", strip=True) if loc_el else ""

        salary = ""
        closing = ""
        raw: dict[str, str] = {}
        for row in panel.select("div.vacancy-details-headers"):
            lbl_el = row.select_one(".vacancy-header-text")
            val_el = row.select_one(".vacancy-body-text")
            if not lbl_el or not val_el:
                continue
            label = lbl_el.get_text(" ", strip=True)
            value = val_el.get_text(" ", strip=True)
            if label == "Job Ref" and value:
                raw["Job Ref"] = value
            elif label == "Salary":
                salary = value
            elif label == "Closing Date":
                closing = value
            elif label == "Location" and not location:
                location = value

        description = ""
        details_left = panel.select_one("div.vacancy-details-left")
        if details_left is not None:
            hr = details_left.find("hr")
            if hr is not None:
                after_html = "".join(str(sib) for sib in hr.next_siblings)
                description = clean_emails(feeds.text(after_html))

        url = f"{base_url}#v-{jid}"
        apply_a = panel.select_one('a[href*="/ApplyNow/"]')
        apply_url = urljoin(base_url, apply_a["href"].strip()) if apply_a else url

        jobs.append(
            feeds.J(
                id_=jid,
                title=title,
                location=location,
                url=url,
                description=description,
                posted="",
                closing=closing,
                salary=salary,
                apply_url=apply_url,
                raw=raw or None,
            )
        )
    return jobs


def parse_nao_list(html: str, base_url: str = NAO_URL) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one("div.entry")
    if container is None:
        raise RuntimeError("NAO: missing div.entry")

    jobs: list[dict] = []
    for a in container.select('a[href*="xcdrecruit__Site_ExternalPositionDetails"]'):
        href = a.get("href", "").strip()
        if not href:
            continue
        url = urljoin(base_url, href)
        jid = parse_qs(urlparse(url).query).get("id", [""])[0].strip()
        title = a.get_text(" ", strip=True)
        jobs.append(
            feeds.J(
                id_=jid,
                title=title,
                url=url,
                apply_url=url,
            )
        )
    return jobs


def parse_nao_job(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one("div.pbBody")
    if body is None:
        raise RuntimeError("NAO: missing div.pbBody")

    rows: dict[str, str] = {}
    for tr in body.select("table.detailList tr"):
        th = tr.find("th")
        td = tr.find("td")
        if th is None or td is None:
            continue
        label = th.get_text(" ", strip=True)
        value = feeds.text(str(td)).strip()
        rows[label] = value

    closing = feeds.iso(rows.get("Close date", ""))
    location = rows.get("Location", "")

    min_sal = rows.get("Minimum salary", "")
    max_sal = rows.get("Maximum salary", "")
    if rows.get("Salary"):
        salary = rows["Salary"]
    elif min_sal and max_sal and min_sal != max_sal:
        salary = f"{min_sal} - {max_sal}"
    else:
        salary = min_sal or max_sal

    desc_headings = (
        "Job description",
        "Responsibilities",
        "Skills required",
        "Educational requirements",
    )
    sections = [
        f"{heading}\n{rows[heading]}"
        for heading in desc_headings
        if rows.get(heading)
    ]
    description = clean_emails("\n\n".join(sections))

    return {
        "closing": closing,
        "salary": salary,
        "location": location,
        "description": description,
    }


def parse_gla_list(html: str, base_url: str = GLA_URL) -> tuple[int, list[dict]]:
    soup = BeautifulSoup(html, "html.parser")
    m = re.search(
        r"Showing\s+\d+\s*-\s*\d+\s+of\s+(\d+)\s+results",
        soup.get_text(" "),
    )
    if m is None:
        raise RuntimeError("GLA: missing results count")
    total = int(m.group(1))

    jobs: list[dict] = []
    for card in soup.select("div.card"):
        time_el = card.find("time")
        if time_el is None:
            continue
        a = card.select_one("h2 a[href]")
        if a is None:
            continue
        title = a.get_text(" ", strip=True)
        url = urljoin(base_url, a["href"].strip())
        jid = urlparse(url).path.lstrip("/")

        salary = ""
        raw: dict[str, str] = {}
        for li in card.find_all("li"):
            li_text = li.get_text(" ", strip=True)
            if li_text.startswith("Salary:"):
                salary = li_text[len("Salary:") :].strip()
            elif li_text.startswith("Reference Number:"):
                ref = li_text[len("Reference Number:") :].strip()
                if ref:
                    raw["Reference Number"] = ref

        closing = time_el.get("datetime", "").strip()
        jobs.append(
            feeds.J(
                id_=jid,
                title=title,
                url=url,
                closing=closing,
                salary=salary,
                apply_url=url,
                raw=raw or None,
            )
        )
    return total, jobs


def parse_gla_job(html: str, base_url: str = GLA_URL) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    comp = soup.select_one(".field--name-field-c-j-page-components")
    if comp is None:
        raise RuntimeError("GLA: missing .field--name-field-c-j-page-components")

    for block in comp.select("#block-gla-disability-confident-block"):
        block.decompose()

    description = clean_emails(feeds.text(str(comp)))
    link = soup.select_one(".field--name-field-c-j-job-link a[href]")
    apply_url = urljoin(base_url, link["href"].strip()) if link else ""
    return {
        "description": description,
        "apply_url": apply_url,
    }


def parse_wales_list(html: str, base_url: str = WALES_URL) -> tuple[int, list[dict]]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table.solr_search_list")
    m = re.search(r"(\d+)\s+results\s+match", soup.get_text(" "))
    if table is None or m is None:
        raise RuntimeError("Wales: missing table.solr_search_list or results total")
    total = int(m.group(1))

    jobs: list[dict] = []
    for tr in table.select("tr.search_res"):
        a = tr.select_one("a.subject[href]")
        cells = tr.find_all("td")
        if a is None or len(cells) < 3:
            continue
        title = a.get_text(" ", strip=True)
        url = urljoin(base_url, a["href"].strip())
        closing = cells[1].get_text(" ", strip=True)
        jid = cells[2].get_text(" ", strip=True)
        jobs.append(
            feeds.J(
                id_=jid,
                title=title,
                url=url,
                closing=closing,
                apply_url=url,
            )
        )
    return total, jobs


def parse_wales_job(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    fields = soup.select("div.hform_field_label_pos_left")
    if not fields:
        raise RuntimeError("Wales: missing div.hform_field_label_pos_left")

    salary = ""
    location = ""
    desc_parts: list[str] = []

    for row in fields:
        lbl_el = row.select_one(".hform_lbl_text")
        val_el = row.select_one(".form_value")
        if lbl_el is None or val_el is None:
            continue
        label = lbl_el.get_text(" ", strip=True)
        value = feeds.text(str(val_el)).strip()
        if label == "Salary range or pay band":
            salary = value
        elif label == "Location (s)":
            location = value

        if label in ("Vacancy title", "Closing date") or label.startswith("Contact point"):
            continue
        desc_parts.append(f"{label}: {value}")

    description = clean_emails("\n\n".join(desc_parts))
    return {
        "salary": salary,
        "location": location,
        "description": description,
    }


def parse_nics_list(html: str, base_url: str = NICS_URL) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    stories = soup.select("div.jobs-story")
    if not stories:
        raise RuntimeError("NICS: missing div.jobs-story")

    jobs: list[dict] = []
    for story in stories:
        a = story.select_one("h2 a[href]")
        if a is None:
            continue
        url = urljoin(base_url, a["href"].strip())
        qs = parse_qs(urlparse(url).query)
        jid = (qs.get("ID") or qs.get("id") or [""])[0].strip()

        full_title = a.get_text(" ", strip=True)
        m = re.match(r"^(IRC\d+)\s*-\s*(.+)$", full_title)
        if m:
            ref = m.group(1)
            title = m.group(2).strip()
        else:
            ref = ""
            title = full_title

        company = ""
        salary = ""
        location = ""
        for p in story.find_all("p"):
            strong = p.find("strong")
            if strong is None:
                continue
            label = strong.get_text(" ", strip=True).rstrip(":").strip().upper()
            val_parts = [
                sib.get_text(" ", strip=True) if hasattr(sib, "get_text") else str(sib)
                for sib in strong.next_siblings
            ]
            value = " ".join(part.strip() for part in val_parts if part.strip()).strip()
            if label == "REF" and not ref:
                ref = value
            elif label == "DEPARTMENT":
                company = value
            elif label == "SALARY":
                salary = value
            elif label == "LOCATION":
                location = value

        closing = ""
        date_el = story.select_one("span.jobs-date")
        if date_el is not None:
            closing_raw = date_el.get_text(" ", strip=True)
            closing = re.sub(
                r"^Closing\s+Date\s*:\s*", "", closing_raw, flags=re.IGNORECASE
            ).strip()

        raw = {"REF": ref} if ref else None
        job = feeds.J(
            id_=jid,
            title=title,
            location=location,
            url=url,
            closing=closing,
            salary=salary,
            apply_url=url,
            raw=raw,
        )
        job["company"] = company
        jobs.append(job)
    return jobs


def parse_nics_job(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    blurb = soup.select_one("div.jobs-blurb")
    if blurb is None:
        raise RuntimeError("NICS: missing div.jobs-blurb")
    description = clean_emails(feeds.text(str(blurb)))
    return {"description": description}


def read_senedd(org: dict, delay: float, known) -> list[dict]:
    resp = feeds.http("GET", org["slug"], delay)
    jobs = parse_senedd(resp.text, org["slug"])
    for job in jobs:
        if job["id"] in known:
            job["description"] = ""
    return jobs


def read_nao(org: dict, delay: float, known) -> list[dict]:
    resp = feeds.http("GET", org["slug"], delay)
    jobs = parse_nao_list(resp.text, org["slug"])
    for job in jobs:
        if job["id"] in known:
            continue
        detail = feeds.http("GET", job["url"], delay)
        info = parse_nao_job(detail.text)
        job["closing"] = feeds.iso(info.get("closing", ""))
        job["salary"] = info.get("salary", "")
        job["location"] = info.get("location", "")
        job["description"] = info.get("description", "")
    return jobs


def read_gla(org: dict, delay: float, known) -> list[dict]:
    resp = feeds.http("GET", org["slug"], delay)
    total, jobs = parse_gla_list(resp.text, org["slug"])
    seen = {job["id"] for job in jobs}

    page = 1
    while len(jobs) < total:
        sep = "&" if "?" in org["slug"] else "?"
        page_url = f"{org['slug']}{sep}page={page}"
        page_resp = feeds.http("GET", page_url, delay)
        _, more = parse_gla_list(page_resp.text, page_url)
        added = 0
        for job in more:
            if job["id"] not in seen:
                seen.add(job["id"])
                jobs.append(job)
                added += 1
        if added == 0:
            break
        page += 1

    if len(jobs) < total:
        raise RuntimeError(f"read {len(jobs)} of {total}")

    for job in jobs:
        if job["id"] in known:
            continue
        detail = feeds.http("GET", job["url"], delay)
        info = parse_gla_job(detail.text, job["url"])
        job["description"] = info.get("description", "")
        if info.get("apply_url"):
            job["apply_url"] = info["apply_url"]
    return jobs


def read_wales(org: dict, delay: float, known) -> list[dict]:
    wales_delay = max(delay, 10)
    resp = feeds.http("GET", org["slug"], wales_delay)
    total, jobs = parse_wales_list(resp.text, org["slug"])
    if len(jobs) < total:
        raise RuntimeError(f"read {len(jobs)} of {total}")

    for job in jobs:
        if job["id"] in known:
            continue
        detail = feeds.http("GET", job["url"], wales_delay)
        info = parse_wales_job(detail.text)
        job["salary"] = info.get("salary", "")
        job["location"] = info.get("location", "")
        job["description"] = info.get("description", "")
    return jobs


def read_nics(org: dict, delay: float, known) -> list[dict]:
    resp = feeds.http("GET", org["slug"], delay)
    jobs = parse_nics_list(resp.text, org["slug"])
    for job in jobs:
        if job["id"] in known:
            continue
        detail = feeds.http("GET", job["url"], delay)
        info = parse_nics_job(detail.text)
        job["description"] = info.get("description", "")
    return jobs


CUSTOM = {
    "senedd": read_senedd,
    "nao": read_nao,
    "gla": read_gla,
    "wales": read_wales,
    "nics": read_nics,
}


def selftest() -> int:
    fixtures_dir = os.path.join(HERE, "fixtures")

    def load_fixture(name: str) -> str:
        with open(os.path.join(fixtures_dir, name), encoding="utf-8") as f:
            return f.read()

    checks = 0

    def check(label: str, cond: bool, detail: str = "") -> None:
        nonlocal checks
        if not cond:
            msg = f"FAIL: {label}" + (f" ({detail})" if detail else "")
            print(msg)
            sys.exit(1)
        checks += 1
        print(f"PASS: {label}")

    senedd_html = load_fixture("senedd_list.html")
    nao_list_html = load_fixture("nao_list.html")
    nao_job_html = load_fixture("nao_job.html")
    gla_list_html = load_fixture("gla_list.html")
    gla_job_html = load_fixture("gla_job.html")
    wales_list_html = load_fixture("wales_list.html")
    wales_job_html = load_fixture("wales_job.html")
    ni_list_html = load_fixture("ni_list.html")
    ni_job_html = load_fixture("ni_job.html")

    # 1. Senedd parser checks
    senedd_jobs = parse_senedd(senedd_html)
    check(
        "senedd 150056 fields",
        len(senedd_jobs) == 2
        and senedd_jobs[0]["id"] == "150056"
        and senedd_jobs[0]["title"] == "Brand and Design Officer"
        and senedd_jobs[0]["location"] == "Cardiff Bay"
        and senedd_jobs[0]["salary"] == "£32,028 - £37,076 (Management Band 3 – EO)"
        and senedd_jobs[0]["closing"] == "2026-12-09",
    )
    check(
        "senedd 149842 fields",
        senedd_jobs[1]["id"] == "149842"
        and senedd_jobs[1]["title"] == "ICT Network Engineer"
        and senedd_jobs[1]["location"] == "Cardiff Bay"
        and senedd_jobs[1]["salary"] == "£38,930 - £46,445 (Management Band 2 – HEO)"
        and senedd_jobs[1]["closing"] == "2026-12-02",
    )
    check(
        "senedd 150056 apply_url and description",
        senedd_jobs[0]["apply_url"] == "https://jobs.senedd.wales/ApplyNow/u9dEP7qyiWo"
        and "subject to security vetting" in senedd_jobs[0]["description"],
    )

    # 2. NAO list and job parser checks
    nao_jobs = parse_nao_list(nao_list_html)
    check(
        "nao list fields",
        len(nao_jobs) == 1
        and nao_jobs[0]["id"] == "aJmQ40000000Ax3KAE"
        and nao_jobs[0]["title"] == "Graduate Audit Associate (ACA Training Scheme)"
        and nao_jobs[0]["location"] == ""
        and nao_jobs[0]["salary"] == ""
        and nao_jobs[0]["closing"] == "",
    )
    nao_job = parse_nao_job(nao_job_html)
    check(
        "nao job fields",
        nao_job["closing"] == "2026-12-10"
        and nao_job["salary"] == ""
        and nao_job["location"] == ""
        and "Build a career with purpose" in nao_job["description"]
        and "Who Can Apply?" in nao_job["description"],
    )

    # 3. GLA list and job parser checks
    gla_total, gla_jobs = parse_gla_list(gla_list_html)
    check(
        "gla list total and first job",
        gla_total == 9
        and len(gla_jobs) == 2
        and gla_jobs[0]["id"]
        == "take-part/working-city-hall/current-vacancies/senior-campaign-lead-1"
        and gla_jobs[0]["title"] == "Senior Campaign Lead"
        and gla_jobs[0]["location"] == ""
        and gla_jobs[0]["salary"] == "£54,524 per annum"
        and gla_jobs[0]["closing"] == "2026-12-08",
    )
    check(
        "gla list second job",
        gla_jobs[1]["id"] == "audit-manager"
        and gla_jobs[1]["title"] == "Audit Manager"
        and gla_jobs[1]["location"] == ""
        and gla_jobs[1]["salary"] == "£71,025.00 ~ £79,723.00"
        and gla_jobs[1]["closing"] == "2026-11-29",
    )
    gla_job = parse_gla_job(gla_job_html)
    check(
        "gla job fields",
        "About the team" in gla_job["description"]
        and "Disability Confident" not in gla_job["description"]
        and gla_job["apply_url"].startswith(
            "https://london-gov.jobs2web.com/glaopdc/job/"
        ),
    )

    # 4. Wales list and job parser checks
    wales_total, wales_jobs = parse_wales_list(wales_list_html)
    check(
        "wales list total and first job",
        wales_total == 12
        and len(wales_jobs) == 2
        and wales_jobs[0]["id"] == "4338"
        and wales_jobs[0]["title"] == "Student Planner"
        and wales_jobs[0]["location"] == ""
        and wales_jobs[0]["salary"] == ""
        and wales_jobs[0]["closing"] == "2026-11-30",
    )
    check(
        "wales list second job",
        wales_jobs[1]["id"] == "4365"
        and wales_jobs[1]["title"] == "Cadw Custodian – Kidwelly Castle (Part time)"
        and wales_jobs[1]["location"] == ""
        and wales_jobs[1]["salary"] == ""
        and wales_jobs[1]["closing"] == "2026-12-01",
    )
    wales_job = parse_wales_job(wales_job_html)
    check(
        "wales job fields",
        wales_job["salary"] == "SEO £47,675 to £56,445"
        and wales_job["location"] == "Pan Wales"
        and "annual plan of audit engagements" in wales_job["description"]
        and "Contact point" not in wales_job["description"]
        and "@" not in wales_job["description"],
    )

    # 5. NICS list and job parser checks
    nics_jobs = parse_nics_list(ni_list_html)
    check(
        "nics list first job",
        len(nics_jobs) == 2
        and nics_jobs[0]["id"] == "89bac69d-d537-48bd-b6e2-d7379ff65989"
        and nics_jobs[0]["title"]
        == "Higher Professional Technical Officer (HPTO) Deputy Conservation Manager"
        and nics_jobs[0]["location"] == "7A Station Road, Moira"
        and nics_jobs[0]["salary"] == "£37,694 - £38,990 (under review)"
        and nics_jobs[0]["closing"] == "2026-12-18"
        and nics_jobs[0]["company"] == "Department for Communities",
    )
    check(
        "nics list second job",
        nics_jobs[1]["id"] == "02d59dc4-c1d7-48a0-96c2-abd0272ebeea"
        and nics_jobs[1]["title"]
        == "Higher Scientific Officer – Research Scientist"
        and nics_jobs[1]["location"].startswith("AFBI Crossnacreevy")
        and nics_jobs[1]["salary"] == "£37,694 - £38,990 (under review)"
        and nics_jobs[1]["closing"] == "2026-12-04"
        and nics_jobs[1]["company"]
        == "Agri-Food and Biosciences Institute Northern Ireland (AFBI)",
    )
    nics_job = parse_nics_job(ni_job_html)
    check(
        "nics job fields",
        "Further appointments may be made" in nics_job["description"]
        and "@" not in nics_job["description"],
    )

    # 6. Reader tests with fake feeds.http
    gla_list_2 = gla_list_html.replace(
        "of <strong>9</strong> results", "of <strong>2</strong> results"
    )
    wales_list_2 = wales_list_html.replace("12 results match", "2 results match")

    use_patched_totals = False
    wales_delays: list[float] = []

    def fake_http(method: str, url: str, delay: float = 0):
        if "cais.tal.net" in url:
            wales_delays.append(delay)
        if url == SENEDD_URL:
            return SimpleNamespace(text=senedd_html)
        if url == NAO_URL:
            return SimpleNamespace(text=nao_list_html)
        if "xcdrecruit__Site_ExternalPositionDetails" in url:
            return SimpleNamespace(text=nao_job_html)
        if url == GLA_URL or url.startswith(GLA_URL + "?page="):
            return SimpleNamespace(
                text=gla_list_2 if use_patched_totals else gla_list_html
            )
        if url.startswith("https://www.london.gov.uk/"):
            return SimpleNamespace(text=gla_job_html)
        if url == WALES_URL:
            return SimpleNamespace(
                text=wales_list_2 if use_patched_totals else wales_list_html
            )
        if "cais.tal.net" in url:
            return SimpleNamespace(text=wales_job_html)
        if url == NICS_URL:
            return SimpleNamespace(text=ni_list_html)
        if "vacancies-details.aspx" in url:
            return SimpleNamespace(text=ni_job_html)
        raise AssertionError(f"Unexpected URL in selftest: {url}")

    orig_http = feeds.http
    orig_argv = sys.argv[:]
    feeds.http = fake_http
    try:
        org_map = {o["platform"]: o for o in ORGS}

        # Unchanged totals must raise RuntimeError("read X of Y")
        gla_raised = False
        try:
            read_gla(org_map["gla"], 1, set())
        except RuntimeError as exc:
            gla_raised = "read 2 of 9" in str(exc)
        check("gla unchanged total raises RuntimeError", gla_raised)

        wales_raised = False
        try:
            read_wales(org_map["wales"], 1, set())
        except RuntimeError as exc:
            wales_raised = "read 2 of 12" in str(exc)
        check("wales unchanged total raises RuntimeError", wales_raised)
        check(
            "wales enforces minimum 10s delay",
            bool(wales_delays) and all(d >= 10 for d in wales_delays),
        )

        # Patched totals in memory so GLA (2) and Wales (2) pass
        use_patched_totals = True

        def db_rows(db_path: str) -> list[tuple]:
            with sqlite3.connect(db_path) as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
                tables = [r[0] for r in cur.fetchall()]
                if not tables:
                    return []
                tbl = tables[0]
                cur.execute(f"SELECT id, description FROM {tbl}")
                return cur.fetchall()

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.sqlite")
            csv_path = os.path.join(tmpdir, "test.csv")

            sys.argv = [orig_argv[0], "--all"]
            rc1 = runner.run(
                "public_extra",
                "Public bodies (extra)",
                ORGS,
                db_path,
                csv_path,
                custom=CUSTOM,
            )
            rows1 = db_rows(db_path)
            check(
                "first run saves all 9 jobs with descriptions",
                rc1 == 0 and len(rows1) == 9 and all(r[1] for r in rows1),
            )

            sys.argv = [orig_argv[0], "--all"]
            rc2 = runner.run(
                "public_extra",
                "Public bodies (extra)",
                ORGS,
                db_path,
                csv_path,
                custom=CUSTOM,
            )
            rows2 = db_rows(db_path)
            check(
                "second run adds no rows and keeps descriptions",
                rc2 == 0 and len(rows2) == 9 and all(r[1] for r in rows2),
            )

            db_limit = os.path.join(tmpdir, "limit.sqlite")
            csv_limit = os.path.join(tmpdir, "limit.csv")
            sys.argv = [orig_argv[0], "--all", "--limit", "1"]
            rc_limit = runner.run(
                "public_extra",
                "Public bodies (extra)",
                [org_map["gla"]],
                db_limit,
                csv_limit,
                custom=CUSTOM,
            )
            rows_limit = db_rows(db_limit)
            check(
                "--limit 1 saves one job",
                rc_limit == 0 and len(rows_limit) == 1 and bool(rows_limit[0][1]),
            )
    finally:
        feeds.http = orig_http
        sys.argv = orig_argv

    print(f"SELFTEST PASSED ({checks} checks)")
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    return runner.run(
        "public_extra",
        "Public bodies (extra)",
        ORGS,
        os.path.join(HERE, "public_extra.sqlite"),
        os.path.join(HERE, "public_extra_jobs.csv"),
        custom=CUSTOM,
    )


if __name__ == "__main__":
    sys.exit(main())
