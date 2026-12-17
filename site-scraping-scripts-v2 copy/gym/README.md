# Interview and Test Gym

A private practice app for the things that come after you apply: online tests, interviews and assessment centres.
It runs only on your computer (`http://127.0.0.1:7610`) and uses only Python's standard library.

## Start it

* **Mac:** double-click `start_gym.command`. The first time, open Terminal once and run `chmod +x start_gym.command` in this folder (macOS may also ask you to allow it). It uses `../../venv-mac/bin/python` if that exists, otherwise `python3`.
* **Windows:** double-click `start_gym.bat`.
* **Or by hand:** `python server.py` (add `--open` to open your browser). `FEATURE_PORT` changes the port.
* Mission Control starts it for you using `feature.json`. The gym also works on its own.

## What is in it

* **Online tests:** numerical (tables and charts), verbal (True / False / Cannot say), situational judgement (including public-sector style) and logical reasoning. Practice mode explains each answer straight away; exam mode is timed and shows everything at the end.
* **Interview questions and mock interviews:** a bank by type, with tips. The mock gives you preparation time and answer time. You type your answer, and you can record yourself to replay.
* **Practise for one job:** pick a saved or tracked job (or search, or paste an advert). It builds questions and a test mix and shows the advert line behind each one.
* **My examples:** your STAR stories, tagged by skill, with suggestions and a list of skills you have no example for.
* **Interview dates:** with a day-by-day plan. Applications you marked `interview` appear automatically until you give them a date.
* **Progress, daily 5-minute drill, spaced repetition of mistakes, assessment centre exercises, printable crib sheet.**

## About the numbers

Numerical and logical questions, their right answers, the wrong options and the worked solutions are all made by ordinary code. AI is never used for them. Verbal and judgement questions are a hand-written bank. Judgement answers are opinion, and the explanation says why one response is better.

## About AI (optional)

The app works fully with AI off. AI is used only when you press a button that says so, and the button shows how many requests it will use. It sends advert text for job questions, and your own written answer only when you press "Get AI feedback". AI text is always labelled, and AI-written extra questions have a "this question is wrong" button. The AI helper is `../ai/ai_client.py`, unchanged.

## Your data

Your answers, examples, dates and results are in `gym/data/gym.sqlite` only. **Data and settings** has "Export everything" and "Delete everything". Recordings are never saved by the gym; they live in the browser tab until you download them. Job databases, the shortlist and the application desk are opened read-only and never changed.

## Testing it

```
python make_fake_data.py /tmp/fake-project        (makes a pretend project)
python server.py --selftest --root /tmp/fake-project
python server.py --selftest                       (builds its own temporary fake project)
```

The self-test uses temporary data and no network. `fixtures/ai_client.py` is a copy of your AI helper that is only used inside the pretend project; it is never installed into your real `ai/` folder.

## What I assumed

* The gym folder is `site-scraping-scripts/gym/`. `--root PATH` means `PATH/site-scraping-scripts`.
* In your job databases the `source` column may hold either the key or the label, so lookups try both, then fall back to the job id alone.
* Shortlist `site` is a label and application desk keys are `<source key>:<job id>` (split at the first colon). A shortlist label that matches nothing in `sources.py` still shows, but its advert cannot be read.
* If a database is busy or unreadable the app skips it and says so. Searching is capped at about 3 seconds per database.
* Mission Control (`http://127.0.0.1:7600`) may read `/api/health` and `/api/summary` from the browser, so those two answer that one origin.
* To add "Prepare for this employer" to Mission Control, add `"company_action": {"label": "Prepare for this employer", "path": "/company"}` to `feature.json`. The `/company?name=` page already exists.
