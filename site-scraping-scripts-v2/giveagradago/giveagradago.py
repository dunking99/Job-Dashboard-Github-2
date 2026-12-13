#!/usr/bin/env python3
"""Give a Grad a Go jobs connector. Uses the site's public search API."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

# Shared helpers live one folder above this connector.
PARENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PARENT))
import common  # noqa: E402
import gov_common as gov  # noqa: E402

SOURCE = "giveagradago"
LABEL = "Give a Grad a Go"
FOLDER = Path(__file__).resolve().parent
DB_NAME = "giveagradago.sqlite"
CSV_NAME = "giveagradago_jobs.csv"
SEARCH_URL = "https://giveagradago.com/graduate-jobs-search/?q="
API_URL = "https://secure.giveagradago.com/api/jobs"
JOB_ROOT = "https://giveagradago.com"
PAGE_SIZE = 100
MIN_DELAY = 0.8


def arg_parser():
    parser = gov.base_args("Scrape live jobs from Give a Grad a Go", MIN_DELAY, default_delay=1.0)
    parser.add_argument(
        "--details", action="store_true",
        help="accept the dashboard's details flag; descriptions are normally already in the bulk API response",
    )
    return parser


def text_or_unknown(value):
    value = gov.txt(value)
    return value


def list_names(value):
    """Turn an API label object/list into its exact human-readable labels."""
    if isinstance(value, dict):
        name = text_or_unknown(value.get("name"))
        return [] if name == common.UNK else [name]
    if isinstance(value, list):
        result = []
        for item in value:
            if isinstance(item, dict):
                name = text_or_unknown(item.get("name"))
            else:
                name = text_or_unknown(item)
            if name != common.UNK and name not in result:
                result.append(name)
        return result
    return []


def requested_radius(page_html):
    """Read the radius passed by the site's own embedded search widget, when present."""
    soup = BeautifulSoup(page_html, "html.parser")
    script = soup.find("script", id="gagago-search-script")
    if script:
        raw = script.get("json-query", "")
        try:
            query = json.loads(raw)
            radius = query.get("radius")
            if radius is not None:
                return str(radius)
        except (TypeError, ValueError):
            pass
    # The widget's observed default is used only if the page omits its config.
    return "50000"


def fallback_listing_count(page_html):
    """Count the server-rendered job links, if the site supplies its fallback list."""
    soup = BeautifulSoup(page_html, "html.parser")
    ids = set()
    for a in soup.find_all("a", href=True):
        m = re.search(r"/graduate-jobs/[^/?#]+/(\d+)/?", a["href"])
        if m:
            ids.add(m.group(1))
    return len(ids)


def api_get(http, run, page, radius):
    params = {
        "page": page,
        "per_page": PAGE_SIZE,
        "q": "",
        "radius": radius,
        "sort": "publish_at",
        "sort_dir": "desc",
    }
    response = http.get(
        API_URL,
        params=params,
        headers={"Origin": "https://giveagradago.com", "Referer": SEARCH_URL},
    )
    common.count_call(run.conn, SOURCE)
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(f"The jobs API did not return JSON (HTTP {response.status_code})") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise RuntimeError("Unexpected jobs API response: missing data list")
    return payload


def api_fields(record):
    """Normalize fields available directly in each public search-API job record."""
    job_id = record.get("id")
    if job_id is None or str(job_id).strip() == "":
        raise ValueError("API job record has no stable numeric id")

    links = record.get("links") or {}
    share = links.get("share")
    job_url = urljoin(JOB_ROOT, str(share)) if share else common.UNK

    location = record.get("location") or {}
    if isinstance(location, dict):
        location_value = text_or_unknown(location.get("name"))
        locations = [location_value] if location_value != common.UNK else []
        # Keep separate explicitly-labelled locations if a future API response supplies them.
        for value in location.get("locations", []) if isinstance(location.get("locations"), list) else []:
            name = text_or_unknown(value.get("name") if isinstance(value, dict) else value)
            if name != common.UNK and name not in locations:
                locations.append(name)
    elif isinstance(location, list):
        locations = list_names(location)
    else:
        locations = []

    job_types = list_names(record.get("job_type"))
    for item in list_names(record.get("additional_job_types")):
        if item not in job_types:
            job_types.append(item)

    sectors = []
    industry = text_or_unknown(record.get("industry"))
    if industry != common.UNK:
        sectors.append(industry)
    for item in list_names(record.get("secondary_industries")):
        if item not in sectors:
            sectors.append(item)

    # The API has no structured country field for these jobs. Do not infer one from a postcode.
    country = text_or_unknown(record.get("country"))
    if country == common.UNK and isinstance(location, dict):
        country = text_or_unknown(location.get("country"))

    close_raw = record.get("applications_close")
    deadline_raw = record.get("applications_close_human")
    deadline = text_or_unknown(deadline_raw)
    if deadline == common.UNK and close_raw:
        deadline = text_or_unknown(close_raw)

    description = gov.html_to_text(record.get("you_do_description"))
    contract_labels = list_names(record.get("job_type")) + list_names(record.get("additional_job_types"))
    contract_labels = list(dict.fromkeys(contract_labels))

    # The site's `links.apply` is its own candidate-portal workflow, not an employer's
    # external application URL. Keep it as extra raw data; apply_url falls back to the job.
    portal_apply = links.get("apply")
    apply_url = job_url

    employer = record.get("company") if isinstance(record.get("company"), dict) else {}
    advertised_company = text_or_unknown(record.get("company_name"))
    if advertised_company == common.UNK and employer.get("is_recruiter") is False:
        advertised_company = text_or_unknown(employer.get("name"))

    extras = {
        "api_job_id": str(job_id),
        "api_posted_at": text_or_unknown(record.get("publish_at")),
        "employer_website": text_or_unknown(employer.get("company_website"))
                           if employer.get("is_recruiter") is False else common.UNK,
        "job_types": job_types,
        "sectors": sectors,
        "contract": "; ".join(contract_labels) if contract_labels else common.UNK,
        "country": country,
        "deadline_text": deadline,
        "benefits": list_names(record.get("benefits")),
        "remote_status": text_or_unknown(record.get("remote_status")),
        "experience_level": text_or_unknown((record.get("experience_level") or {}).get("name")
                                             if isinstance(record.get("experience_level"), dict)
                                             else record.get("experience_level")),
        "workplace": text_or_unknown(record.get("extracted_status")),
        "company_name_as_advertised": text_or_unknown(record.get("company_name")),
        "board_apply_url": text_or_unknown(portal_apply),
    }

    return {
        "job_id": str(job_id),
        "title": text_or_unknown(record.get("title")),
        "company": advertised_company,
        "location": "; ".join(locations) if locations else common.UNK,
        "salary": text_or_unknown(record.get("salary_display")),
        "description": description,
        "posted_date": gov.iso(record.get("publish_at")),
        "closing_date": gov.iso(close_raw),
        "job_url": job_url,
        "apply_url": apply_url,
        "raw_record": extras,
    }


def old_job(run, job_id):
    row = run.conn.execute(
        "SELECT job_id,title,company,location,salary,description,posted_date,closing_date,job_url,apply_url,raw_record "
        "FROM jobs WHERE source=? AND job_id=?", (SOURCE, str(job_id))
    ).fetchone()
    if not row:
        return None
    keys = ("job_id", "title", "company", "location", "salary", "description", "posted_date",
            "closing_date", "job_url", "apply_url", "raw_record")
    saved = dict(zip(keys, row))
    try:
        raw = json.loads(saved["raw_record"] or "{}")
        if not isinstance(raw, dict):
            raw = {}
    except (TypeError, ValueError):
        raw = {}
    saved["raw_record"] = raw
    return saved


def keep_saved_values(saved, incoming):
    """Merge API values without ever replacing a stored known value with _unknown_."""
    merged = dict(saved)
    for field in ("title", "company", "location", "salary", "description", "posted_date",
                  "closing_date", "job_url", "apply_url"):
        value = incoming.get(field)
        if value not in (None, "", common.UNK):
            merged[field] = value
    raw = dict(saved.get("raw_record") or {})
    raw.update({k: v for k, v in (incoming.get("raw_record") or {}).items()
                if v not in (None, "", common.UNK, [])})
    merged["raw_record"] = raw
    return merged


def extract_jobposting_description(page_html):
    soup = BeautifulSoup(page_html, "html.parser")
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            payload = json.loads(script.string or script.get_text())
        except (TypeError, ValueError):
            continue
        nodes = payload if isinstance(payload, list) else [payload]
        if isinstance(payload, dict) and isinstance(payload.get("@graph"), list):
            nodes.extend(payload["@graph"])
        for node in nodes:
            if isinstance(node, dict) and node.get("@type") == "JobPosting" and node.get("description"):
                return gov.html_to_text(node["description"])
    return common.UNK


def detail_description(http, url):
    if url in (None, "", common.UNK):
        return common.UNK
    page = http.get(url)
    return extract_jobposting_description(page.text)


def patch_list_fields(saved, incoming):
    """For existing descriptions, refresh only title, salary, and closing date from the live listing."""
    patched = dict(saved)
    changed = False
    for field in ("title", "salary", "closing_date"):
        value = incoming.get(field)
        if value not in (None, "", common.UNK) and value != saved.get(field):
            patched[field] = value
            changed = True
    if changed:
        old_raw = dict(saved.get("raw_record") or {})
        new_raw = incoming.get("raw_record") or {}
        # Keep saved raw values unless the API sent a known replacement.
        for key in ("deadline_text", "api_posted_at"):
            value = new_raw.get(key)
            if value not in (None, "", common.UNK):
                old_raw[key] = value
        patched["raw_record"] = old_raw
    return patched, changed


def main():
    args = arg_parser().parse_args()
    if args.limit < 0:
        print("--limit must be zero or a positive number", file=sys.stderr)
        return 1

    FOLDER.mkdir(parents=True, exist_ok=True)
    run = gov.Run(SOURCE, LABEL, FOLDER, DB_NAME, CSV_NAME, args)
    http = gov.Http(args.delay, MIN_DELAY, ua=gov.BROWSER_UA)
    blocked = False
    failed = False
    note = ""

    try:
        # Read the actual search page first, then use the public JSON API the page's
        # search widget calls. This is the bulk route; no job-card scraping is needed.
        listing_response = http.get(SEARCH_URL)
        radius = requested_radius(listing_response.text)
        fallback_count = fallback_listing_count(listing_response.text)

        first_payload = api_get(http, run, 1, radius)
        meta = first_payload.get("meta") or {}
        facets = first_payload.get("facets") or {}
        total_value = facets.get("total_job_count")
        if total_value is None:
            total_value = meta.get("total")
        if total_value is None:
            raise RuntimeError("The jobs API did not provide its total job count")
        site_total = int(total_value)
        run.total(site_total)
        if fallback_count and fallback_count != site_total:
            print(f"  Note: page fallback shows {fallback_count} links; API count is {site_total}.", flush=True)

        process_cap = args.limit if args.limit else None
        processed = 0
        ids_seen = set()
        page_no = 1
        expected_last_page = int(meta.get("last_page") or 1)
        api_raw_count = 0

        def process_record(record):
            nonlocal processed
            try:
                incoming = api_fields(record)
                saved = old_job(run, incoming["job_id"])
                known = run.known(incoming["job_id"])

                if not known:
                    if incoming["description"] == common.UNK:
                        incoming["description"] = detail_description(http, incoming["job_url"])
                    run.save(incoming, of=site_total)
                elif args.force:
                    if incoming["description"] == common.UNK and not saved.get("description"):
                        incoming["description"] = detail_description(http, incoming["job_url"])
                    merged = keep_saved_values(saved, incoming)
                    run.save(merged, refresh=True, of=site_total)
                elif saved and saved.get("description") in (None, "", common.UNK):
                    # Use the full description from the bulk record first; only visit a
                    # detail page if the API omitted it.
                    if incoming["description"] == common.UNK:
                        incoming["description"] = detail_description(http, incoming["job_url"])
                    merged = keep_saved_values(saved, incoming)
                    run.save(merged, refresh=True, of=site_total)
                else:
                    patched, changed = patch_list_fields(saved or {}, incoming)
                    if changed:
                        run.save(patched, refresh=True, of=site_total)
                    else:
                        run.skip(incoming["title"], incoming["company"], of=site_total)
            except gov.Blocked:
                raise
            except Exception as exc:
                run.fail(str(record.get("id", "job")), f"{type(exc).__name__}: {exc}")
            processed += 1

        # Process each API page as it arrives. If a later page fails, earlier jobs
        # remain saved; only a fully-read list can replace the live job_order.
        while True:
            payload = first_payload if page_no == 1 else api_get(http, run, page_no, radius)
            data = payload.get("data") or []
            if not isinstance(data, list):
                raise RuntimeError("Unexpected jobs API page: data is not a list")
            api_raw_count += len(data)
            for record in data:
                jid = str(record.get("id", ""))
                if not jid or jid in ids_seen:
                    continue
                ids_seen.add(jid)
                run.listed(jid)
                if process_cap is None or processed < process_cap:
                    process_record(record)
            if not data:
                break
            if page_no >= expected_last_page and len(ids_seen) >= site_total:
                break
            if page_no >= expected_last_page and not payload.get("meta", {}).get("last_page") and len(data) < PAGE_SIZE:
                break
            page_no += 1
            # When metadata is absent or wrong, ask subsequent pages until the advertised
            # total is covered; an empty response below terminates safely.

        if api_raw_count > len(ids_seen):
            print("  Note: API repeated job IDs; duplicates were ignored.", flush=True)
        complete = (not args.limit and not run.failed and len(ids_seen) == site_total)
        if not complete and not args.limit and len(ids_seen) != site_total:
            failed = True
            note = f"Incomplete list: API advertised {site_total} jobs but returned {len(ids_seen)} unique IDs."
        if args.limit:
            note = f"Limit run: processed at most {args.limit} jobs; the complete live list was not committed."
        exit_code = run.finish(complete=complete, note=note)
        return max(exit_code, 1 if (failed or args.limit) else 0)

    except gov.Blocked as exc:
        blocked = True
        note = f"Blocked: {exc}"
        return run.finish(complete=False, blocked=True, note=note)
    except Exception as exc:
        failed = True
        note = f"Scrape failed: {type(exc).__name__}: {exc}"
        print(note, file=sys.stderr, flush=True)
        return run.finish(complete=False, note=note)


if __name__ == "__main__":
    raise SystemExit(main())
