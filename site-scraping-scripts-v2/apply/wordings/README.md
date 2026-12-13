# `wordings/` — Part 1: read-only application wording collector

Python 3 standard library only. Place this folder inside `apply/` and run from it:

```sh
python3 collect.py --limit 10 --delay 1
python3 collect.py --portal 'Greenhouse EU' --limit 10 --delay 2
```

The default input is `adverts.csv`; the default database is `wordings.sqlite`. `--limit` is the maximum number of successfully read public forms per run; a gone advert does not count, and the collector tries another advert for the same company. `--portal` is matched case-insensitively against Greenhouse, Greenhouse EU, Ashby, Lever, Workday, SmartRecruiters, or Workable. `--delay` is clamped to at least one second between requests.

## Read-only behavior

The collector makes public reads only. Most endpoints use HTTP GET; Ashby uses the permitted read-only `ApiJobPosting` GraphQL POST. It never signs in, creates accounts, submits applications, or uploads files. HTTP 401/403/429/451 responses are persisted as blocked-host records and those hosts are skipped on future runs. It does not retry a blocked host or attempt to circumvent a challenge. HTTP 404/410 is treated as a gone advert and the next advert for that company may be tried. Other failures are reported without silently relabeling them as a successful form read.

## Supported parsing

- Greenhouse public jobs API, including nested `compliance.questions` and `demographic_questions.questions` with `answer_options`; Greenhouse EU uses the shared `boards-api.greenhouse.io` host.
- Ashby public `ApiJobPosting` GraphQL `applicationForm` and `surveyForms`, including selectable values.
- Lever public `/apply` HTML, native selects/radio/checkbox groups, hidden `baseTemplate` custom cards, surveys, and grouped questions (one row per question).
- Workable public form JSON.
- SmartRecruiters and Workday public application-page HTML reads where available. A page inspection with no static choice controls is recorded as `inspected`, not falsely counted as a form with extractable questions.

The `questions` table stores only choice and multichoice (dropdown/tick-box) questions. Its primary key is `(advert_url, section, field)`. `options_json` retains the source choices. The additional `collection_runs` table records successful reads, inspections, and blocked hosts so the collector can resume safely.

## Verification and live results

Run offline tests with:

```sh
python3 -m unittest discover -s tests -v
```

The suite covers real saved Greenhouse nested responses and a real Lever `/apply` HTML page as well as offline fixtures for each parser. The current test count and live sample results are in `REPORT.md`; logs are included as `live_*_refreshed.log`. Collection is a bounded smoke sample, not the full CSV crawl. The database retains the successful rows and a no-retry audit trail for observed blocks.
