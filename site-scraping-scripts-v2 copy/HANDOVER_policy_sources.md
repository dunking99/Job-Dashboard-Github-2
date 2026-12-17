# Handover: policy / think-tank / charity / research / international sources (25 Nov 2026, paused)

Python: `venv-mac/bin/python`. beautifulsoup4 was installed into venv-mac today (CharityJob and Jobs.ac.uk scripts need it).

## Done and tested
| Piece | State |
| --- | --- |
| `policy_orgs/feeds.py` | Shared readers: Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Teamtailor, Personio, BambooHR, Pinpoint (custom domains too), Workday, SuccessFactors (sfrmk), iCIMS, plain careers page (`page`, optional `render` = headless JS, optional `--chrome` fallback via CDP port 9235). |
| `policy_orgs/runner.py` | Shared loop: one org at a time, failures isolated, `[n/N] new/refreshed title \| company` lines, `Summary:` line, exit 0/1/2, `--limit --delay(min 1) --org --list --chrome --all`, tables `org_runs` + `job_order` (live list at last full run). |
| `policy_orgs/policy_orgs.py` | ~105 think tanks / policy bodies (UK + Brussels). **Full run done: 3 min 14 s, 137 jobs stored** (most think tanks list 0-3 vacancies; checked by reading pages: "no vacancies" is real). 15 sites are `chrome_only` (Cloudflare: IISS, IFS, King's Fund, Health Foundation, SMF, TBI, Policy Exchange, Bright Blue, TI UK, Chatham House page, Clingendael, IEEP, WFD, Centre for Net Zero). Chatham House Workable feed = 0 today. Royal Society (Occupop) gives 0: not solved. |
| W4MP (existing) | Runs: 150 live jobs on the site, 132 new, DB now 306. |
| CharityJob (existing) | `--limit 5` OK (site headline 3,000, 103 pages). Full run not done (~1 h with descriptions). |
| Jobs.ac.uk (existing) | **Site down** ("cyber security issue", every page HTTP 500). Script also only searches 9 keywords: needs an all-jobs mode when the site is back. |

## Half-built
- `intl_orgs/intl_orgs.py` (written, uses policy_orgs/runner+feeds): UN Careers **tested: 434 listed** (3 saved in test). Not yet tested: UNDP (Oracle, 120 jobs seen by probe), UNICEF (HTML), World Bank (headless; probe saw 88), IMF (Workday, 19), EBRD (sfrmk, 43), Council of Europe (Avature, 8), ECB (Avature, 13), OSCE (headless), NATO (headless Taleo, selectors guessed), EPSO tables + traineeship pages, EP Gestmax (0 traineeships open). OECD, EIB, Council of the EU = chrome_only.
- Not built: finder dashboards (ports 7530-7539), `sources.py` entries, launchers, CONNECTOR_SPECS sections, `apply/NEW_SOURCE_PLATFORMS.md` rows.
- Not built (probed): EuroBrussels (country pages `/jobs/<country>` list all jobs, plain HTML - easy), 80,000 Hours board (1,005 roles, Algolia; read via headless page), EURAXESS (plain HTML, not probed further). Blocked by Cloudflare (need real Chrome): Impactpool, UNjobs, Devex, Third Sector, PRWeek. Guardian Jobs closed (redirects to a Sept 2026 notice). Civil Society jobs / Dods: no answer. PoliticsHome /jobs 404. Idealist, Escape the City: reachable, not probed.

## Next steps (in order)
1. `cd site-scraping-scripts/intl_orgs && ../../venv-mac/bin/python -u intl_orgs.py --org UNDP --limit 3` - repeat for each body (UNICEF, World Bank, IMF, EBRD, Council of Europe, Central Bank, OSCE, NATO, EPSO, Parliament); fix what fails.
2. Full run: `../../venv-mac/bin/python -u intl_orgs.py` (estimate: ~900 jobs, one detail request each at 1 s = ~15-20 min; not measured).
3. Alex, optional: open a Chrome on port 9235, then `python policy_orgs.py --chrome` and `python intl_orgs.py --chrome` for the Cloudflare sites.
4. CharityJob full run (Alex): `cd site-scraping-scripts/charityjob && ../../venv-mac/bin/python -u charityjob.py` (~1 h, not measured).
5. Build EuroBrussels, 80,000 Hours, EURAXESS; then one finder per group (copy finder_prospects, ports 7530+), sources.py, launchers, spec sections, platform rows.
- Probe scripts (detect.py, guess.py, netcap.py) were in the session scratchpad and may be gone.

## Update (resumed, then stopped again)
- Files check: feeds.py, runner.py, policy_orgs.py and intl_orgs.py all compile.
- runner.py change: a `--limit` test now also stops the readers opening detail pages after the limit (class `Known`), so tests are quick.
- UNDP test: failed with a connection error after many retries (the whole run took 30 min with nothing saved). A single direct request had worked minutes before (113 jobs, about 5 s per request). The site is slow or flaky: test it again later.
- **Stopped because the disk is down to 3.0 GB free** (the agreed minimum). policy_orgs + intl_orgs together are under 2 MB, so the space is going elsewhere (the other helper?). Free some space before going on.
- Still untested: UNICEF, World Bank, IMF, EBRD, Council of Europe, ECB, OSCE, NATO, EPSO, European Parliament. The rest of "Next steps" above is unchanged.
