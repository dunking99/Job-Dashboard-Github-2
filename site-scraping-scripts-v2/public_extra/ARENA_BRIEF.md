# TASK: write one Python scraper, `public_extra.py`, for five UK public employers

Reply once, do not ask questions. If something is missing, make the simplest safe choice and list it under "Assumptions".

## 1. Context
- I collect job adverts into SQLite databases. I am not a professional developer.
- **Assume you cannot visit these sites.** Use only the HTML below (saved 29 Nov 2026, trimmed: long text ends `[cut]`, styling classes removed). Never invent URLs or selectors.
- Python 3.10+, `requests`, `beautifulsoup4` (`html.parser`).

## 2. Layout and existing helpers
Write `site-scraping-scripts/public_extra/public_extra.py`. Fixtures are already in `public_extra/fixtures/`. Two existing modules in `../policy_orgs/` do saving, printing, command line and exit codes. **Do not rewrite or re-print them.**

```python
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "policy_orgs"))
import runner, feeds
```
- `feeds.http("GET", url, delay)` returns a `requests` response (`.text`). It waits `delay` seconds between calls, retries server errors, and raises `feeds.Blocked` on 403, 429 or a challenge page. Never work around a block.
- `feeds.text(html)` returns readable plain text.
- `feeds.iso(value)` returns `YYYY-MM-DD` or `""`. It reads every date format shown below.
- `feeds.J(id_, title, location="", url="", description="", posted="", closing="", salary="", apply_url="", raw=None)` returns a job dict with keys `id title location url apply_url description posted closing salary raw` (it applies `iso` to the dates). You may add a `company` key.
- `runner.run(source, label, orgs, db_file, csv_file, custom={platform: reader})` returns the exit code. Each `org` is `{"name":..., "platform":..., "slug": list_url}`. It handles `--limit --delay (min 1) --org --list --all`, prints one line per job, writes the database and CSV, and keeps going if one organisation raises.
- `reader(org, delay, known)` returns J dicts for **every** listed job. `known` holds this organisation's stored ids. For each job test `jid in known` **exactly once** (the test counts towards `--limit`). If true, do not open its page: return the list fields with an empty description (the runner keeps the stored one). If false, open the job page.

Use `source="public_extra"`, `label="Public bodies (extra)"`, `public_extra.sqlite` and `public_extra_jobs.csv` in `HERE`.

## 3. Sites

| name | platform | list URL (`slug`) |
|---|---|---|
| Senedd | `senedd` | https://jobs.senedd.wales/ |
| National Audit Office | `nao` | https://www.nao.org.uk/about-us/jobs/current-vacancies/ |
| Greater London Authority | `gla` | https://www.london.gov.uk/take-part/working-city-hall/current-vacancies |
| Welsh Government | `wales` | https://cais.tal.net/vx/lang-en-GB/mobile-0/appcentre-ext/brand-7/candidate/jobboard/vacancy/3/adv/ |
| Northern Ireland Civil Service | `nics` | https://irecruit-ext.hrconnect.nigov.net/jobs/vacancies.aspx |

### Rules for all five
- Join relative links with `urljoin`. Unknown values stay `""`. **Never guess**; `posted` is always empty.
- Remove email addresses from descriptions (replace with `[email removed]`). Put no personal names or emails in any other field.
- If the expected list container is missing, raise `RuntimeError` (so a changed page is not read as "no jobs").
- `apply_url` = job URL unless stated.

### Senedd (one request; no job pages)
- Container `div.vacancy-list`. Each `div.panel.panel-default` is a job: title `h3.vacancy-job-title`, location `h3.vacancy-list-header-location`.
- id = number in the `div[id^=v-]`. URL = list URL + `#v-<id>`.
- Inside it, `div.vacancy-details-headers` hold label (`.vacancy-header-text`) and value (`.vacancy-body-text`): Job Ref (keep in `raw`), Salary, Closing Date.
- Description = the text after the `<hr/>` in `div.vacancy-details-left`. apply_url = the `/ApplyNow/` link.

### National Audit Office
- List: container `div.entry`; jobs are links containing `xcdrecruit__Site_ExternalPositionDetails`. id = the `id` query value; title = link text (always). No links = no vacancies.
- Job page (`div.pbBody`, `table.detailList`, rows `th` label / `td` value): closing = Close date (day/month/year); salary and location from their rows (seen empty); description = Job description, Responsibilities, Skills required, Educational requirements, each with its heading.

### Greater London Authority
- List: total from the text `Showing 1-9 of 9 results` (numbers sit in `<strong>` tags). Jobs are `div.card` elements containing a `<time>`: title and link `h2 a` (**links are not all under `/current-vacancies/`**); id = link path without the leading `/`; salary after the `Salary:` label; Reference Number into `raw` (not unique); closing = `time[datetime]`.
- Only one page has been seen. If fewer jobs than the total, request `?page=1`, `?page=2`, ... until the total is reached or a page adds nothing new. Mark this as an assumption.
- Job page: description = headings and text inside `.field--name-field-c-j-page-components`, excluding `#block-gla-disability-confident-block`; apply_url = the link inside `.field--name-field-c-j-job-link`.

### Welsh Government
- **Use `max(delay, 10)` seconds on this host** (its robots.txt asks for 10).
- List: total from `12 results match`; rows `table.solr_search_list tr.search_res`: `a.subject` (title, URL), second cell closing, third cell id.
- Only one page seen (12 of 12); do not invent paging.
- Job page: each `div.hform_field_label_pos_left` has a label `.hform_lbl_text` and value `.form_value`. salary = `Salary range or pay band`; location = `Location (s)`. Description = every `Label: value` pair except `Vacancy title`, `Closing date` and the `Contact point...` field.

### Northern Ireland Civil Service
- List: **only** `div.jobs-story` blocks (links repeat in the footer). `h2 a`: URL, id = its `ID` query value, title with the leading `IRC123456 - ` removed (keep that reference in `raw`). `<p><strong>LABEL: </strong>value</p>`: DEPARTMENT into `company`, SALARY, LOCATION. closing = `span.jobs-date`. If there is no `div.jobs-story`, raise.
- Job page: description = `div.jobs-blurb`. The apply link needs a login, so apply_url = job URL.

For GLA and Welsh Government, if the jobs read are fewer than the site's total, raise `RuntimeError("read X of Y")`.

## 4. Functions, self-test and expected answers
Provide `parse_senedd(html)`, `parse_nao_list(html)`, `parse_gla_list(html) -> (total, jobs)`, `parse_wales_list(html) -> (total, jobs)`, `parse_nics_list(html)` (job lists are J dicts), `parse_nao_job(html)`, `parse_gla_job(html)`, `parse_wales_job(html)`, `parse_nics_job(html)` (dicts of the fields found), and the five readers.

`--selftest` (check for it **before** calling `runner.run`) uses only the fixtures, replaces `feeds.http` with a fake returning an object with `.text`, uses a temporary database, and no internet. **Type these expected values in by hand.** `-` means empty.

| Parser | id | title | location | salary | closing |
|---|---|---|---|---|---|
| senedd | 150056 | Brand and Design Officer | Cardiff Bay | £32,028 - £37,076 (Management Band 3 – EO) | 2026-12-09 |
| senedd | 149842 | ICT Network Engineer | Cardiff Bay | £38,930 - £46,445 (Management Band 2 – HEO) | 2026-12-02 |
| nao list | aJmQ40000000Ax3KAE | Graduate Audit Associate (ACA Training Scheme) | - | - | - |
| gla list (total 9) | take-part/working-city-hall/current-vacancies/senior-campaign-lead-1 | Senior Campaign Lead | - | £54,524 per annum | 2026-12-08 |
| gla list | audit-manager | Audit Manager | - | £71,025.00 ~ £79,723.00 | 2026-11-29 |
| wales list (total 12) | 4338 | Student Planner | - | - | 2026-11-30 |
| wales list | 4365 | Cadw Custodian – Kidwelly Castle (Part time) | - | - | 2026-12-01 |
| nics list | 89bac69d-d537-48bd-b6e2-d7379ff65989 | Higher Professional Technical Officer (HPTO) Deputy Conservation Manager | 7A Station Road, Moira | £37,694 - £38,990 (under review) | 2026-12-18 |
| nics list | 02d59dc4-c1d7-48a0-96c2-abd0272ebeea | Higher Scientific Officer – Research Scientist | starts `AFBI Crossnacreevy` | £37,694 - £38,990 (under review) | 2026-12-04 |

- NICS companies: `Department for Communities`; `Agri-Food and Biosciences Institute Northern Ireland (AFBI)`.
- Senedd 150056: apply_url `https://jobs.senedd.wales/ApplyNow/u9dEP7qyiWo`; description contains `subject to security vetting`.
- NAO job: closing `2026-12-10`; salary and location empty; description contains `Build a career with purpose` and `Who Can Apply?`.
- GLA job: description contains `About the team`, not `Disability Confident`; apply_url starts `https://london-gov.jobs2web.com/glaopdc/job/`.
- Wales job: salary `SEO £47,675 to £56,445`; location `Pan Wales`; description contains `annual plan of audit engagements`, not `Contact point` or `@`.
- NICS job: description contains `Further appointments may be made`, no `@`.
- Readers: in the test, change the fixtures' totals in memory (GLA `9` and Wales `12` to `2`) so they pass; unchanged, both must raise. A second run adds no rows and keeps descriptions. `--limit 1` saves one job.

Print one line per check, then `SELFTEST PASSED (N checks)` or exit 1 at the first failure.

## 5. Reply format
1. Three lines: what it does and does not do.
2. The complete script in one code block, nothing omitted.
3. Test output. You do not have `runner.py` or `feeds.py`: if you can run code, test against your own small stand-ins and say so. If you cannot, write "NOT RUN". Never invent output.
4. Assumptions.

## 6. Fixtures

### `fixtures/senedd_list.html`

```html
<div class="vacancy-list">
<div class="panel panel-default">
<div class="panel-heading">
<div class="row">
<div>
<h3 class="vacancy-list-header-title vacancy-job-title toggleable header-toggleable">Brand and Design Officer</h3>
</div>
<div class="pull-right">
<h3 class="vacancy-list-header-location vacancy-body-text">Cardiff Bay</h3>
</div>
</div>
</div>
<div class="panel-body collapse panel-collapse vacancies-section row" id="v-150056">
<div class="vacancy-panel vacancy-panel-background">
<div class="vacancy-details-left" id="vacancy-details-150056">
<div class="row vacancy-details-headers">
<div>
<strong><span class="vacancy-header-reference vacancy-header-text">Job Ref</span></strong>
</div>
<div>
<strong><span class="vacancy-body-text">SC-045-26</span></strong>
</div>
</div>
<div class="row vacancy-details-headers">
<div>
<strong><span class="vacancy-header-location vacancy-header-text">Location</span></strong>
</div>
<div>
<strong><span class="vacancy-body-text">Cardiff Bay</span></strong>
</div>
</div>
<div class="row vacancy-details-headers">
<div>
<strong><span class="vacancy-header-salary vacancy-header-text">Salary</span></strong>
</div>
<div>
<strong><span class="vacancy-body-text">£32,028 - £37,076 (Management Band 3 – EO)</span></strong>
</div>
</div>
<div class="row vacancy-details-headers vacancy-closing-date">
<div>
<strong><span class="vacancy-header-closing-date vacancy-header-text">Closing Date</span></strong>
</div>
<div>
<strong><span class="vacancy-body-text">Wednesday, December 9, 2026</span></strong>
</div>
</div>
<hr/>
<p>
<span class="vacancy-body-text">Duration: This is a temporary role to last for a period of 12 months, there is a [cut]<br/>
The Brand and Design team supports colleagues across the Senedd to create communications [cut]<br/>
This role is an important part of the future development of the team. We're looking for [cut]<br/>
A successful brand service is approachable, responsive and makes it easy for colleagues [cut]<br/>
You'll be joining a collaborative and supportive Communications team at an exciting time, [cut]<br/>
Welsh language criteria:
<br/>The language skills for this post have been assessed as follows:
<br/>• Listening: Understand discussions and instructions even on unfamiliar topics. (Level 4)
<br/>• Speaking: Able to speak and engage in discussion at length, confidently and without [cut]<br/>• Reading: Understand correspondence, newspaper articles and reports aimed at fluent [cut]<br/>• Writing: Able to write different types of texts in styles that are appropriate to the [cut]<br/>
These skills will be assessed as part of the selection process.
<br/>
For more information, please view the job description.
<br/>
Pattern of Working
<br/>This is a full-time post although flexible working arrangements will be considered, [cut]<br/>
Please note recruitment will normally be at the minimum of the band.
<br/>The successful candidate will be subject to security vetting.
<br/></span>
</p>
</div>
<div class="vacancy-details-right" id=""><a class="btn btn-block btn-apply-now vacancy-apply-now-tooltip" href="/ApplyNow/u9dEP7qyiWo">
<span class="vacancy-apply-now-button">Apply Now</span>
</a></div>
</div>
</div>
</div>
<div class="panel panel-default">
<div class="panel-heading">
<div class="row">
<div>
<h3 class="vacancy-list-header-title vacancy-job-title toggleable header-toggleable">ICT Network Engineer</h3>
</div>
<div class="pull-right">
<h3 class="vacancy-list-header-location vacancy-body-text">Cardiff Bay</h3>
</div>
</div>
</div>
<div class="panel-body collapse panel-collapse vacancies-section row" id="v-149842">
<div class="vacancy-panel vacancy-panel-background">
<div class="vacancy-details-left" id="vacancy-details-149842">
<div class="row vacancy-details-headers">
<div>
<strong><span class="vacancy-header-reference vacancy-header-text">Job Ref</span></strong>
</div>
<div>
<strong><span class="vacancy-body-text">SC-043-26</span></strong>
</div>
</div>
<div class="row vacancy-details-headers">
<div>
<strong><span class="vacancy-header-location vacancy-header-text">Location</span></strong>
</div>
<div>
<strong><span class="vacancy-body-text">Cardiff Bay</span></strong>
</div>
</div>
<div class="row vacancy-details-headers">
<div>
<strong><span class="vacancy-header-salary vacancy-header-text">Salary</span></strong>
</div>
<div>
<strong><span class="vacancy-body-text">£38,930 - £46,445 (Management Band 2 – HEO)</span></strong>
</div>
</div>
<div class="row vacancy-details-headers vacancy-closing-date">
<div>
<strong><span class="vacancy-header-closing-date vacancy-header-text">Closing Date</span></strong>
</div>
<div>
<strong><span class="vacancy-body-text">Wednesday, December 2, 2026</span></strong>
</div>
</div>
<hr/>
<p><span class="vacancy-body-text">Second advert text.</span></p>
</div>
<div class="vacancy-details-right" id=""><a class="btn btn-block btn-apply-now vacancy-apply-now-tooltip" href="/ApplyNow/xfe7aXrmBwU">
<span class="vacancy-apply-now-button">Apply Now</span>
</a></div>
</div>
</div>
</div>
</div>
```

### `fixtures/nao_list.html`

```html
<div class="entry content flow">
<ul class="wp-block-list">
<li><a href="https://nao.my.site.com/xcdrecruit__Site_ExternalPositionDetails?id=aJmQ40000000Ax3KAE">Graduate Audit Associate (ACA Training Scheme)</a></li>
</ul>
</div>
```

### `fixtures/nao_job.html`

```html
<div class="pbBody"><div><div class="pbSubheader brandTertiaryBgr first tertiaryPalette"><h3>Vacancy</h3></div><div class="pbSubsection"><table class="detailList"><tr><th class="labelCol vfLabelColTextWrap first">Job title</th><td class="data2Col first"><span>Graduate Audit Associate (ACA Training Scheme) September 2027</span></td></tr><tr><th class="labelCol vfLabelColTextWrap">Minimum salary</th><td class="data2Col"></td></tr><tr><th class="labelCol vfLabelColTextWrap">Maximum salary</th><td class="data2Col"></td></tr><tr><th class="labelCol vfLabelColTextWrap">Location</th><td class="data2Col"></td></tr><tr><th class="labelCol vfLabelColTextWrap last">Close date</th><td class="data2Col last"><span>10/12/2026</span></td></tr></table></div></div><div><div class="pbSubheader brandTertiaryBgr tertiaryPalette"><h3>Job description</h3></div><div class="pbSubsection"><table class="detailList"><tr><th class="labelCol vfLabelColTextWrap first">Job description</th><td class="data2Col first"><span>Graduate Audit Associate (ACA Training Scheme) Build a career with purpose. Become a [cut]<br/>[cut]</span></td></tr><tr><th class="labelCol vfLabelColTextWrap">Responsibilities</th><td class="data2Col"><span>What You'll Do As part of an audit team, you'll work on some of [cut]<br/>[cut]</span></td></tr><tr><th class="labelCol vfLabelColTextWrap">Skills required</th><td class="data2Col"><span>You'll be a great fit if you: • Enjoy analysing information and solving problems [cut]<br/>[cut]</span></td></tr><tr><th class="labelCol vfLabelColTextWrap last">Educational requirements</th><td class="data2Col last"><span>Who Can Apply? We welcome applications from graduates from all degree disciplines. [cut]<br/>[cut]</span></td></tr></table></div></div></div>
```

### `fixtures/gla_list.html`

```html
<div>Showing <strong>1</strong>-<strong>9</strong> of <strong>9</strong> results found</div>
<div class="card group">
<div>
<h2 class="h4">
<a href="/take-part/working-city-hall/current-vacancies/senior-campaign-lead-1">
<span>Senior Campaign Lead</span>
</a>
</h2>
<div>
<p><strong>Page type: Job</strong></p>
</div>
<div>
<ul>
<li>
<span>
<strong>Salary:</strong>
</span>£54,524 per annum
</li> <li>
<span>
<strong>Reference Number:</strong>
</span>6017
</li> <li>
<span>
<strong>Closing date:</strong>
</span><time datetime="2026-12-08T23:59:00Z">Tue, 08/12/2026 - 23:59</time>
</li> </ul>
</div>
</div>
</div>
<div class="card group">
<div>
<h2 class="h4">
<a href="/audit-manager">
<span>Audit Manager</span>
</a>
</h2>
<div>
<p><strong>Page type: Job</strong></p>
</div>
<div>
<ul>
<li>
<span>
<strong>Salary:</strong>
</span>£71,025.00 ~ £79,723.00
</li> <li>
<span>
<strong>Reference Number:</strong>
</span>MOPAC- DARA
</li> <li>
<span>
<strong>Closing date:</strong>
</span><time datetime="2026-11-29T23:59:59Z">Sun, 29/11/2026 - 23:59</time>
</li> </ul>
</div>
</div>
</div>
```

### `fixtures/gla_job.html`

```html
<div class="container" id="block-pagetitle">
<h1 class="h1">
<span>Principal Policy and Comms. Officer x2</span>
</h1>
</div>
<div>
<div>
<section class="has-light-bg">
<h2 class="h2" id="key-info-heading">Key information</h2>
<div>
<p>
<span>Salary:</span>
<span>£58,217</span>
</p>
<p>
<span>Reference:</span>
<span>6195</span>
</p>
<p>
<span>Application closing date:</span>
<span>
<time datetime="2026-12-13T23:59:00Z">Sun, 13/12/2026 - 23:59</time>
</span>
</p>
</div>
</section>
</div>
<div>
</div>
<div>
<div class="field field--name-field-c-j-page-components field--type-entity-reference-revisions field--label-hidden field__items">
<div class="field__item">
<div class="page-section">
<div>
<div class="section-title">
<h2 class="h2" id="chief-finance-officers-directorate-1583337-title">Chief Finance Officer’s Directorate</h2>
</div>
<div>
<div class="paragraph paragraph--type--rich-text paragraph--view-mode--default">
<div class="rich-text">
<p>Supports the Mayor’s Office and wider GLA on a variety of different aspects: from [cut]</p>
</div>
</div>
<div class="paragraph paragraph--type--rich-text paragraph--view-mode--default">
<div class="rich-text">
<h2 id="about-the-team">About the team</h2>
<p>We're looking for a talented policy and communications professional to join the Overnight [cut]</p>
<p>This is a unique opportunity to work on a high-profile project with significant interest [cut]</p>
</div>
</div>
</div>
</div>
<hr class="page-section__divider"/>
</div>
</div>
</div>
<div id="block-gla-disability-confident-block">
<div class="gla-disability-confident--block">
<a href="https://www.gov.uk/government/collections/disability-confident-campaign">
</a>
<div class="rich-text">
<p>The GLA is proud to be a Level 2: Disability Confident employer. We are committed to [cut]</p>
</div>
</div>
</div>
<div class="field field--name-field-c-j-job-link field--type-entity-reference-revisions field--label-hidden field__item">
<div>
<a class="btn btn--outline" href="https://london-gov.jobs2web.com/glaopdc/job/Union-Street-Principal-Policy-&amp;-Comms-Officer%2C-OVL/1378623955/">Apply here</a>
</div>
</div>
</div>
</div>
```

### `fixtures/wales_list.html`

```html
<div class="results_meta">
<h2>12 results match</h2>
</div>
<table class="table solr_search_list">
<thead>
<tr class="opp_">
<th class="comm_list_thead">Title</th>
<th class="comm_list_thead">Application deadline</th>
<th class="comm_list_thead">Vacancy ID</th>
</tr>
</thead>
<tbody>
<tr class="opp_4338 search_res details_row" data-title="Student Planner">
<td class="comm_list_tbody">
<a class="subject" href="https://cais.tal.net/vx/lang-en-GB/mobile-0/appcentre-1/brand-7/candidate/so/pm/1/pl/3/opp/4338-Student-Planner/en-GB">
Student Planner </a>
</td>
<td class="comm_list_tbody">
30 Nov 2026 </td>
<td class="comm_list_tbody">
4338 </td>
</tr>
<tr class="opp_4365 search_res details_row" data-title="Cadw Custodian – Kidwelly Castle (Part time)">
<td class="comm_list_tbody">
<a class="subject" href="https://cais.tal.net/vx/lang-en-GB/mobile-0/appcentre-1/brand-7/candidate/so/pm/1/pl/3/opp/4365-Cadw-Custodian-Kidwelly-Castle-Part-time/en-GB">
Cadw Custodian – Kidwelly Castle (Part time) </a>
</td>
<td class="comm_list_tbody">
1 Dec 2026 </td>
<td class="comm_list_tbody">
4365 </td>
</tr>
</tbody>
</table>
```

### `fixtures/wales_job.html`

```html
<div class="hform_section">
<div class="hform_field_label_pos_left row">
<label class="control-label eform_field_label">
<span class="hform_lbl_text">Vacancy title</span>
</label>
<div class="form_value">
<p class="form-control-static"><span>Senior Auditor </span></p>
</div>
</div>
<div class="hform_field_label_pos_left row">
<label class="control-label eform_field_label">
<span class="hform_lbl_text">Closing date</span>
</label>
<div class="form_value">
<p class="form-control-static"><span>03/12/2026, 16:00 </span></p>
</div>
</div>
<div class="row hform_field_label_pos_left htmltype-select type_select">
<label class="form-label eform_field_label">
<span class="hform_lbl_text"><span>Salary range or pay band</span></span>
</label>
<div class="form_value hform_value_view item159524">
<div class="form-control-static">SEO £47,675 to £56,445</div> </div>
</div>
<div class="row hform_field_label_pos_left htmltype-mselect type_mselect">
<label class="form-label eform_field_label">
<span class="hform_lbl_text">Location (s)</span>
</label>
<div class="form_value hform_value_view item78763">
<div class="form-control-static">Pan Wales</div> </div>
</div>
<div class="row hform_field_label_pos_left htmltype-textarea type_textarea">
<label class="form-label eform_field_label">
<span class="hform_lbl_text">Purpose of post</span>
</label>
<div class="form_value hform_value_view item161107">
<div class="form-control-static">
<p>The Senior Auditor will manage and undertake the annual plan of audit engagements, which [cut]</p><p>The Senior Auditor will also be expected to run their own audits from beginning to end, [cut]</p><p>We also have some external clients in the Welsh Public Sector. The Senior Auditor takes a [cut]</p><p>In all cases, the Senior Auditor ensures individual assignments are delivered to time, [cut]</p>
</div> </div>
</div>
<div class="row hform_field_label_pos_left htmltype-text type_text">
<label class="form-label eform_field_label">
<span class="hform_lbl_text">Contact point for further information regarding the post</span>
</label>
<div class="form_value hform_value_view item218961">
<div class="form-control-static">jobs@example.invalid</div> </div>
</div>
</div>
```

### `fixtures/ni_list.html`

```html
<div id="ctl00_cphBody_rprVacanciesList_ctl00_pnlItem">
<div class="jobs-story">
<h2> <a href="https://irecruit-ext.hrconnect.nigov.net/jobs/vacancies-details.aspx?ID=89bac69d-d537-48bd-b6e2-d7379ff65989" id="ctl00_cphBody_rprVacanciesList_ctl00_hlnkTitle">IRC330592 - Higher Professional Technical Officer (HPTO) Deputy Conservation Manager</a></h2>
<p><strong>REF: </strong>IRC330592</p>
<p><strong>DEPARTMENT: </strong>Department for Communities</p>
<p><strong>SALARY: </strong>£37,694 - £38,990 (under review)</p>
<p><strong>LOCATION: </strong>7A Station Road, Moira</p>
<span class="jobs-date">Closing Date:
Friday 18 December 2026</span>
</div>
</div>
<div id="ctl00_cphBody_rprVacanciesList_ctl01_pnlItem">
<div class="jobs-story">
<h2> <a href="https://irecruit-ext.hrconnect.nigov.net/jobs/vacancies-details.aspx?ID=02d59dc4-c1d7-48a0-96c2-abd0272ebeea" id="ctl00_cphBody_rprVacanciesList_ctl01_hlnkTitle">IRC332690 - Higher Scientific Officer – Research Scientist</a></h2>
<p><strong>REF: </strong>IRC332690</p>
<p><strong>DEPARTMENT: </strong>Agri-Food and Biosciences Institute Northern Ireland (AFBI) </p>
<p><strong>SALARY: </strong>£37,694 - £38,990 (under review)</p>
<p><strong>LOCATION: </strong>AFBI Crossnacreevy, however, they may, on occasion, also be expected to work at other [cut]</p>
<span class="jobs-date">Closing Date:
Friday 04 December 2026</span>
</div>
</div>
```

### `fixtures/ni_job.html`

```html
<h1>
Higher Professional Technical Officer (HPTO) Deputy Conservation Manager</h1>
<div class="jobs-blurb">
<p>
<ul>
<li>
<p>
<span><strong>Further appointments may be made from this competition should NICS positions become [cut]</strong></span></p>
<p>
<span><strong>Email: </strong><a href="mailto:jobs@example.invalid">jobs@example.invalid</a></span></p>
</li>
</ul>
</p>
</div>
<div id="vacancies-box">
<div id="vacancies-left">
<p>
<strong><a href="/resources/documents/i/r/c/irc330592-candidate-information-booklet---external---final-version.pdf" id="ctl00_cphBody_hlnkCIB">Candidate Information Booklet</a></strong></p>
</div>
<div id="ctl00_cphBody_pnlApply">
<div id="vacancies-right">
<p>
<strong><a href="secure/login.aspx?ID=89bac69d-d537-48bd-b6e2-d7379ff65989" id="ctl00_cphBody_hlnkApply">Apply for this job online</a></strong></p>
</div>
</div>
</div>
```
