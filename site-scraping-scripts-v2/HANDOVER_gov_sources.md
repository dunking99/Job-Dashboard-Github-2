# Handover: government and public-sector sources (25 Nov 2026, paused early)

Python: `venv-mac/bin/python`. Shared helper for all of these: `site-scraping-scripts/gov_common.py` (prints `[n/N] new|stored title | company`, `Summary:` line, exit 0/1/2, saves `job_order` + `last_full_run.json` only after a complete run).

## Done and tested (counts are from our own runs, 25 Nov)
| Source | Script | Stored vs site's own count | Time measured |
| --- | --- | --- | --- |
| NHS Jobs (England + Wales) | `nhsjobs/nhsjobs.py` (XML API, 100 per request) | **11,884 = 11,884** (full) | list 1.1 min |
| NHS Scotland | `nhsscotland/nhsscotland.py` (JobTrain card endpoint) | **834 = 834**, all with descriptions | 15.4 min |
| Jobs Go Public (councils etc.) | `jobsgopublic/jobsgopublic_full.py` (copy; Arena `jobsgopublic.py` unchanged; same DB) | **10,423 = 10,423** (+5 old Arena test rows with a different id format) | 18.1 min |
| Public bodies (BoE, FCA, Ofcom, ICO, National Archives, British Council, BBC, Scottish Gov, NI Assembly) | `public_bodies/public_bodies.py` + `employers.json` | **203 = 203** (sum of each employer's own count) | 3.5 min |
| Find a Job -> now "Work Hub" (jobs.service.gov.uk) | `findajob/findajob.py` (needs its Chrome, port 9230) | **894 of 102,958** (capped test, stopped at page 19) | ~1.6 s per page of 50 |

NHS Jobs descriptions: only 57 adverts opened so far (`--details`, 0.75 s per job, about 2.5 hours for all).

## Registered
- `sources.py`: nhsjobs, nhsscotland, public_bodies (jobsgopublic entry left as it was).
- Finders (copies of finder_prospects, headless-checked NHS Jobs only): `finder_nhsjobs` 7520, `finder_nhsscotland` 7521, `finder_jobsgopublic` 7522, `finder_public_bodies` 7523; launchers in `Site Dashboard/`; added to `finder_all/server.py` and `verify/verify_site.py`.
- `apply/NEW_SOURCE_PLATFORMS.md` written.

## Not done yet
1. **CONNECTOR_SPECS.md sections** for NHS Jobs, NHS Scotland Jobs, Jobs Go Public, Public bodies, Find a Job (verify F1 will fail until added; headings must contain those names).
2. Find a Job: no finder, not in sources.py/finder_all/verify. Full run (see commands).
3. Parliament (Commons/Lords/PDS): parliament.uk is behind Cloudflare ("Just a moment"); it opens in a real Chrome, but the job list page was not found yet (careers pages link to /about/careers/commons/ etc.). Scottish Parliament redirects to a Turnstile check; Senedd job page URL not found; NI Assembly done.
4. Not reachable from this network (US VPN address): NI Civil Service irecruit, WorkInWales, Ofwat, Electoral Commission, Arts Council (403/timeouts). Retry on a UK address.
5. Met Office (TribePad, list URL not found, disabled in employers.json), UKRI, NAO (Salesforce site `nao.my.site.com`), GLA/London councils, LGJobs (bot challenge page), Welsh Government: not built.
6. UKHSA, CMA, Ofgem, AI Security Institute post on Civil Service Jobs: covered by `civilservice/` (not rebuilt, 1,333 jobs from 2 Nov).
7. Known small bug: findajob.py prints "next start page" one too high; resume from the "last page" number it prints.

## Commands for Alex (from `site-scraping-scripts/<folder>`)
- Find a Job full list (~2,060 pages, ~55 min, ~300 MB): double-click `findajob/open_chrome.command`, then
  `../../venv-mac/bin/python findajob.py --start-page 19` (stored jobs are skipped; a full run from page 1, `python findajob.py`, is what saves the live list).
- NHS Jobs descriptions (~2.5 h, resumable): `../../venv-mac/bin/python nhsjobs.py --details`
- Jobs Go Public descriptions (~6 h, resumable): `../../venv-mac/bin/python jobsgopublic_full.py --details-only`
- Refresh any of the others: run the script with no options (or the finder's Update button).
