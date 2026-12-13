Don't ask me questions; state any assumptions you make.

## The goal
I have a tool that fills in job application forms. I write each answer once ("About me": gender, ethnicity, disability, right to work, degree, how I heard about the job, and so on). Companies word their dropdowns differently ("White British", "White - British", "White - English, Welsh, Scottish..."), and my filler only picks an exact match, so most boxes stay blank.

I want a database of **every dropdown and tick-box question, with all of its options, from as many application portals as possible**. Every category, not only diversity questions.

Two parts, in this chat. **Build only part 1, then stop.**
1. (now) A collector that reads application forms and stores every dropdown/tick-box question.
2. (later) A matcher that picks the right option for my saved answer, using a list of wordings built from part 1's data, and learns new ones. Design part 1's storage so this is easy. `best_option` in `existing_code.py` is what part 2 will replace.

## In the zip
- `existing_code.py`: my current Greenhouse reader and matcher. Note `gh_questions` skips the feed's `compliance` and `demographic_questions` sections; yours must not.
- `collected_dropdowns.json`: distinct dropdowns I already have (from Greenhouse).
- `adverts.csv`: up to 3 public advert links per company and site.
- `existing_code.py` also lists my About me fields (`FACT_DEFINITIONS`).

## What to build
- A folder `wordings/` that will sit inside my `apply/` folder. Python 3 standard library only (I run 3.15 on a Mac).
- `collect.py`: reads `adverts.csv`, fetches each form, stores results in `wordings.sqlite`, table `questions(portal, company, advert_url, section, field, label, kind, required, options_json, fetched_at)`, primary key `(advert_url, section, field)`. `kind` is `choice` or `multichoice`.
- One advert per company is enough; try the next one if the first is gone.
- Investigate **each** portal in `adverts.csv` (Greenhouse including the EU one, Ashby, Lever, Workday, SmartRecruiters and the rest). For each, tell me whether its form can be read without signing in, how you know, and support every one that can.
- Command line: `--limit`, `--portal`, `--delay` (at least 1 second per site; the option can only raise it), resumable (skips what is stored), one `[n/N]` line per advert, a final `Summary:` line, exit 0 ok / 1 error / 2 blocked. User-Agent `PersonalJobFinder/1.0`.

## Limits
- Read only. Never sign in, create an account, submit an application or upload anything. A request that only reads a public form is fine whatever its method; anything that could create data is not.
- You do **not** do the full run. Test it live on 10 companies per portal (never fewer than 6 adverts for a portal, if the file has them), at least 50 adverts in total; I run the rest. Many links on companies' own careers sites run on one of these portals underneath: work out which, and count them under that portal.
- If a site blocks you, record it and stop asking that site.

## Proof
Write tests (with saved sample responses, so they run offline), run them, run the small live sample, and show the real output: a table per portal of adverts tried, forms read, dropdowns found. Say what you did not test. Claim only what the output shows. Give me everything as files I can download, including the `wordings/` folder as text files.

Once that works, you may add your own ideas, listed separately.
