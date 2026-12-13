# Graduate Scheme Radar

A small web page that runs only on your computer. It watches the employers you care about, tells you early when their graduate schemes open, close or show up in your job databases, and shows your whole year at a glance.

It reads your job databases but **never changes them**. It writes only inside this `radar/` folder (its own small file in `radar/data/`).

## Start it

* **Mac:** double-click `Start Radar.command`. The first time, macOS may refuse. Right-click it and choose Open, or run `chmod +x "Start Radar.command"` once in Terminal. It uses `../../venv-mac/bin/python` if that exists, otherwise `python3`.
* **Windows:** double-click `Start Radar.bat`.
* Or by hand: `python server.py`, then open http://127.0.0.1:7620 (set `FEATURE_PORT` to use another port).

It also works as part of Mission Control: `feature.json` is included, `/api/health` and `/api/summary` are answered, and the "Add to radar" and "Watch this employer" links open the right page without changing anything by themselves.

## First ten minutes

1. Open **Seed list**, add the employers you want (or "Add all"), remove the rest.
2. Open **Watchlist**, click a scheme and fill in dates **only when you know them** (leave blank otherwise). Mark how sure you are: *Confirmed by me*, *From an advert* or *Estimate*.
3. Press **Check for new adverts**. The first check reads every database once (this can take a minute or two with 2.7 GB). After that it only reads rows added since, which takes seconds.
4. Open **Matches** and press *Confirm* or *Not a match*. The radar remembers both answers.

## Every day

`python radar.py check` looks for new adverts and prints what is new and which alerts are due.
Add `--notify` for a macOS notification (off by default; text is passed to `osascript` as separate arguments, never glued into a script). Other commands: `python radar.py alerts`, `python radar.py ics --out my.ics`, `python radar.py check --full` (re-read everything).

To schedule it on a Mac, run `crontab -e` and add (adjust the path):

    0 8 * * * cd /path/to/site-scraping-scripts/radar && ../../venv-mac/bin/python radar.py check --quiet --notify

On Windows use Task Scheduler with `py -3 radar.py check --quiet` and "Start in" set to this folder.

## What it does

* **Watchlist:** employer, other spellings, sector, scheme, cycle year, opening and closing dates, stage, source link, how sure, notes. Add by hand, from a job, or from CSV; export to CSV.
* **Stage** is worked out from the dates (not open / open / closing soon / closed). You can override it. If your application desk says you applied to a confirmed match, it shows *applied*. **Estimated dates are never treated as fact**: a scheme with estimated dates always shows as "not open" with a dashed "≈ date".
* **Matching:** an advert is proposed when its company name *equals* a watched name or spelling (ignoring Ltd, LLP, plc, UK, Group, "&" vs "and", punctuation and accents) **and** its title has words such as graduate, scheme, programme, trainee, junior, intern - or your scoring file says level Graduate or Trainee. "Deloitte Digital" does **not** match "Deloitte" and "Bank of America" does not match "Bank of England"; add such names as other spellings if you want them.
* **Calendar:** a year timeline, a "next 60 days" list, and `.ics` export with reminders. Event IDs are stable, so importing again does not duplicate.
* **Alerts:** new matches, opens soon, closes in N days (default 7), and estimated openings. Settings are on *Sources and settings*.

## Dates: what is real and what is not

Your data has little history, so the radar cannot see yearly patterns yet. Any expected date is labelled **estimate**, lists the dates it came from and says how many cycles it rests on ("one cycle only - not a pattern yet"). Only dates you marked *confirmed* or *from an advert* count as evidence. **No dates are pre-filled in the seed list**: I did not look dates up, so I did not invent any.

## Trying it on fake data

    python make_fake_data.py ~/radar-fake
    python server.py --root ~/radar-fake --today 2026-12-01
    python server.py --selftest

The selftest builds its own fake project in a temporary folder, uses no internet, and finishes by proving that every file in the fake `site-scraping-scripts` is byte-for-byte unchanged. `--root PATH` points at another project folder (`PATH/site-scraping-scripts`); the radar then keeps its state in a separate test file.

## What I assumed

* `SCRIPTS/sources.py` is read by compiling it in memory (so no `.pyc` is written into your folder). The nine databases from your table are added unless the path is already listed (`EXTRA_SOURCES` at the top of `radarcore.py` is the list to edit).
* The word lists for "looks like a graduate scheme" are `GRAD_WORDS` and `SCORE_LEVELS` at the top of `radarcore.py`.
* The `source` column in each database is used only to look adverts up quickly by primary key.
* Scores, shortlist and desk files are optional; if absent, adverts show as "not scored" and nothing breaks.
* The desk key is split at the **first** colon, so job IDs containing colons work.
* No interview dates are stored by your desk, so none are shown.

## Size and safety

Everything created stays tiny (a few hundred KB). No outside requests, fonts or CDNs. Pages are served only to `127.0.0.1`/`localhost` (checked on every request); anything that changes data is a POST that must carry JSON and must not come from another website. Text from adverts is always shown as plain text, and only http/https links are clickable.
