# AI Job Reader and Employer Dossiers

Two small local web apps for your job dashboard. Both are Python standard library only (nothing to install), both run only on your own computer (`127.0.0.1`), and both only ever **read** your job databases.

| App | Folder | Address | Double-click to start |
|---|---|---|---|
| AI Job Reader | `site-scraping-scripts/job_reader/` | http://127.0.0.1:8640 | `start_job_reader.command` (Mac) / `start_job_reader.bat` (Windows) |
| Employer Dossiers | `site-scraping-scripts/dossiers/` | http://127.0.0.1:8630 | `start_dossiers.command` (Mac) / `start_dossiers.bat` (Windows) |

Set `FEATURE_PORT` to use a different port. Each app works without the other and without Mission Control (`/api/health` and `/api/summary` are there for Mission Control).

## Putting it in place
1. Copy the two folders `job_reader/` and `dossiers/` into your real `site-scraping-scripts/` folder.
2. **Do not copy the `ai/` folder.** The `ai/ai_client.py` here is only the copy needed for testing and is identical to yours.
3. Double-click a launcher. On the Mac it uses `../../venv-mac/bin/python` if that exists, otherwise `python3`.

## AI Job Reader (what to do)
1. Open **What I want** and write a few lines about the jobs you want (not a CV).
2. Open **Read adverts**, choose how many, and look at the plan: it shows the number of adverts and AI requests and how many you have left today. Press Start. You can stop and resume; every advert is saved as soon as it is read, and unchanged adverts are never read twice.
3. **Browse results** to filter and sort by what the AI found. Open any advert to see each fact with its quote. A tick means code found the quote in the advert. A "?" means it did not, so don't trust it.
4. **Accuracy check**: mark facts right or wrong on a sample. The table shows which fields you can trust.

## Employer Dossiers (what to do)
1. First time only: press **Build index** on the home page (a few minutes, about tens of MB). Until then searches only cover adverts your scoring tool has seen ("quick mode").
2. Search an employer. The dossier shows adverts, your history, the Companies House record (only when it is safe), what the Job Reader found, questions to ask, an optional AI briefing and your notes. **Print one page** gives a clean print layout.
3. If the company record is wrong, press "No company record fits" or choose another. It is remembered.

## Safety, in plain words
- Job databases and your tool databases are opened read-only. Nothing in `SCRIPTS` is written except inside `job_reader/` and `dossiers/` (and `ai/ai.sqlite`, by your own AI helper).
- Never reads `.env`, `apply/me/`, `apply/applicant*.json` or `apply/apply.sqlite`. Never logs in, never applies, never sends data anywhere except through `ai_client`.
- Pages opened from Mission Control change nothing and use no AI. Only buttons (POST) do things, and requests from other websites are refused.
- The AI never sees your own writing unless you press a button that says so.

## Testing
```
cd site-scraping-scripts/job_reader
python server.py --selftest                      # builds temporary fake data itself
python make_fake_data.py /tmp/fake               # or build a fake project to look at
python server.py --selftest --root /tmp/fake
cd ../dossiers
python server.py --selftest                      # (needs ../job_reader/make_fake_data.py)
FEATURE_PORT=8641 python server.py --root /tmp/fake   # browse the fake project (set FEATURE_DATA_DIR too, so fake notes stay out of your real folder)
```

## Files your tools keep (all small)
`job_reader/reader.sqlite` (results, your "what I want" text, accuracy marks), `dossiers/dossiers.sqlite` (notes, company choices, saved briefings), `dossiers/index.sqlite` (the search index, safe to delete).
`jobcore.py` is the same file in both folders. If you edit the list of extra databases at the top of it, edit both copies.
