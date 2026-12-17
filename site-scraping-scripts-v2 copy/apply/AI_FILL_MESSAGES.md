# AI autofill: every message, start to finish

**What this is.** A walk-through of what the AI autofill sends to the model and what comes back, using the real templates from the code. The values are made up. The placeholder application is the one from the "Example Graduate Scheme 2027" list. Nothing here is a real request or a real reply, and none of Alex's details appear.

**Where the code is**

| Part | File |
| --- | --- |
| Question and template (`SYSTEM`, the user message) | `apply/ai_fill.py` |
| Request, retry, cache, daily limit, reply check | `ai/ai_client.py` (`ask`, `ask_json`, `_send`) |
| Which boxes go to the AI, and the fallback | `apply/fillers/engine.py` (`answer`, `fill_page`) |

---

## 1. The fixed text

### 1a. System message

Taken from `SYSTEM` in `apply/ai_fill.py` (line 24). Sent as the first message in every request.

```
You answer one question on a job application form for the applicant. Use only the applicant facts given. If the question has choices, reply with exactly one of them, copied exactly as written. If the facts do not answer it, reply null. Never invent a fact, and never guess. Reply as {"answer": "<choice or short answer>" or null}.
```

`ask_json()` in `ai/ai_client.py` (line 351) adds one line to the end of it:

```
Reply with one JSON value only, with no other text.
```

### 1b. User message (one per box)

Built in `ai_fill.answer()` (line 54) with `json.dumps(..., ensure_ascii=False)`. The real message is one line; it is shown here spaced out for reading.

```json
{
  "question": "<the box's label, as scanned from the page>",
  "choices": ["<option>", "<option>"],
  "applicant": {
    "cv": {
      "summaries": "<text from apply/me/cv.json, placeholder here>",
      "sections": "<text from apply/me/cv.json, placeholder here>",
      "skills": "<text from apply/me/cv.json, placeholder here>"
    },
    "details": {
      "city": "<placeholder>",
      "country": "<placeholder>",
      "right_to_work_uk": "<placeholder>",
      "...": "..."
    }
  }
}
```

Notes on the template:
- `choices` is always present. For a text box it is `[]`. Blank options and any option named `"1"` are removed, and the list is capped at 60.
- `cv` holds only the three keys `summaries`, `sections` and `skills`, and only if they are not empty.
- `details` is the applicant's stored details minus the `NEVER_SENT` list (names, email, phone, address, date of birth, CV file, ethnicity, disability and similar), and minus empty values. The 37 keys that can appear are listed in `facts()` in `apply/ai_fill.py`, lines 17-23 and the lines that follow. Placeholder values are shown above.
- The `details` keys that are never sent: `first_name`, `last_name`, `email`, `phone`, `postcode`, and all the sensitive ones.

### 1c. HTTP request

Built in `_send()` in `ai/ai_client.py`.

```
POST http://127.0.0.1:20128/v1/chat/completions
Authorization: Bearer <OMNIROUTE_API_KEY from ai/.env>
Content-Type: application/json
User-Agent: PersonalJobFinder/1.0
x-omniroute-connection: <account id from ai/account.json>   (sent only if set)
```

Body:

```json
{
  "model": "agy/gemini-3.5-flash-lite",
  "messages": [
    {"role": "system", "content": "<system text 1a, with the JSON line added>"},
    {"role": "user", "content": "<user message 1b>"}
  ],
  "temperature": 0.2,
  "max_tokens": 2000,
  "stream": false
}
```

The model name comes from `ai/account.json`, which overrides `ai/.env`. The key is shown here as a placeholder and is never written to a log.

### 1d. Reply

The code expects a normal chat completion. Example (token counts made up):

```json
{
  "id": "<placeholder>",
  "object": "chat.completion",
  "model": "agy/gemini-3.5-flash-lite",
  "choices": [
    {
      "index": 0,
      "message": {"role": "assistant", "content": "{\"answer\": \"Yes\"}"},
      "finish_reason": "stop"
    }
  ],
  "usage": {"prompt_tokens": 2400, "completion_tokens": 12, "total_tokens": 2412}
}
```

`_read_reply()` takes `choices[0].message.content`, then `parse_json()` reads the first `{...}` in it. Code fences or words around the JSON are ignored.

---

## 2. Sequence from Start to finish

Assume: the Test tab is set to AI mode, the placeholder application above is open, and the cache is empty.

1. **Start.** `link_test.py` sets the answer mode to `ai` for this run. `apply.fill_job()` opens the page.
2. **Page 1 checks.** The job is not closed, there is no error page, no sign-in and no robot check. Cookies are dismissed.
3. **Scan.** `scan()` lists the 16 boxes with their labels, types and options.
4. **Box by box, in page order.** For each box, `engine.answer()` runs in AI mode:
   1. `ai_fill.answer()` is called with the label, type and options.
   2. If the label is empty, longer than 400 characters, or one of the three leave-blank phrases, no request is sent and the rules answer.
   3. Otherwise `ask_json()` runs. `ask()` checks the cache first (key = SHA-256 of model, system text, user message, temperature, max tokens). A cache hit returns the saved reply and sends nothing.
   4. On a cache miss, `_send()` reserves one of the 300 daily requests, waits so that sends are at least 1 second apart, and sends the request in 1c.
   5. The reply is read (1d), parsed, and checked (section 3). If it passes, it is saved to the cache.
   6. If the reply is blank or not an option, `fill_page()` uses the stored answer from `applicant.json`. If that is also blank, the rules answer.
   7. The value is typed, clicked, or picked. The answer is recorded with source `guess: AI answered from your details`.
5. **Next.** After the last box, the loop clicks the Next button (never one containing submit, apply, send, finish, confirm).
6. **Repeat** for each page until the Review page, a sign-in or robot check that cannot be passed, a closed job, or 15 pages.
7. **Stop.** Nothing is submitted. The result lists what was filled and what was left, with a screenshot.

---

## 3. The reply check

Accepted only if:
- it is JSON with an `answer` key, and
- `answer` is `null`, or
- if the box has options, `answer` is exactly one of them (same spelling, same capitals), or
- if the box is free text, `answer` is a string of 600 characters or fewer.

Anything else is rejected. A rejected reply is never saved to the cache. `ask_json()` then sends the same message once more with this line added to the end:

```
Your previous reply was invalid. Follow the requested JSON form exactly.
```

If the second reply also fails, the box is left blank for the rules to answer.

---

## 4. Box by box for the placeholder application

"Sent?" means the box reaches the AI step. Expected replies depend on placeholder details and are not real.

| # | Box | Type | Sent to AI? | Expected reply | What happens |
| --- | --- | --- | --- | --- | --- |
| 1 | First name | text | Yes, if it reaches the AI step | `null` (`first_name` is never sent) | Rules answer it |
| 2 | Last name | text | Yes, if it reaches the AI step | `null` | Rules answer it |
| 3 | Email address | text | Yes, if it reaches the AI step | `null` (`email` is never sent) | Rules answer it |
| 4 | Phone number | text | Yes, if it reaches the AI step | `null` (`phone` is never sent) | Rules answer it |
| 5 | Country of residence | dropdown | Yes | One of the 4 options, e.g. `"United Kingdom"` | Picked |
| 6 | Right to work in the UK? | radio | Yes | `"Yes"` (placeholder value) | Ticked |
| 7 | Sponsorship needed? | dropdown | Yes | `"No"` (placeholder value) | Picked |
| 8 | Highest education | dropdown | Yes | e.g. `"Undergraduate degree"` | Picked |
| 9 | Expected graduation | date | Yes | Value from `graduation_month_year`, in the format it is stored in | Typed |
| 10 | Field of study | text | Yes | Value from `field_of_study` | Typed |
| 11 | Interests (checkboxes) | checkboxes | Yes | One of the 4 options. The reply is a single value, so only one tick can come from the AI | Ticked (see caveat) |
| 12 | Preferred location | dropdown | Yes | From `city`/`country` or `null` | Picked |
| 13 | Earliest start date | date | Yes | Value from `available_from` | Typed |
| 14 | Upload CV | file | Not expected. File boxes are handled by the CV rule, not the AI (not verified in this pass) | n/a | Uploaded |
| 15 | Why do you want to join us? | long text | Yes | `null`, or a short answer of 600 characters or fewer | Typed if not null |
| 16 | Data protection notice | checkbox | Not expected. The engine comment says agreement ticks are not given to the model | n/a | Rules answer it |

Expected requests for one fresh run: about 13 to 15 (boxes 1 to 13 and 15, plus 16 if it reaches the AI step). A second run of the same form with the same details would send **0** requests for any box already cached.

---

## 5. Worked examples (box by box)

### Example A: box 1, First name (text box)

User message sent (line shown spaced out):

```json
{
  "question": "First name",
  "choices": [],
  "applicant": {
    "cv": {"summaries": "<placeholder>", "sections": "<placeholder>", "skills": "<placeholder>"},
    "details": {"city": "<placeholder>", "country": "<placeholder>", "...": "..."}
  }
}
```

Reply received:

```json
{"answer": null}
```

Check: passes (`null` is always accepted). Result: `answer()` returns nothing, so `fill_page()` uses `applicant.json`. The box is filled from the stored first name. The stored name is never sent to the AI.

### Example B: box 6, Right to work in the UK? (radio)

User message sent:

```json
{
  "question": "Do you have the right to work in the UK?",
  "choices": ["Yes", "No"],
  "applicant": {"cv": {"...": "..."}, "details": {"right_to_work_uk": "<placeholder, e.g. Yes>", "...": "..."}}
}
```

Reply received:

```json
{"answer": "Yes"}
```

Check: `"Yes"` is one of the choices, exactly as written. Accepted. Result: the radio is ticked and recorded as `guess: AI answered from your details`.

### Example C: box 7, sponsorship (dropdown), with a bad first reply

First request:

```json
{
  "question": "Will you now or in the future need sponsorship for a work visa?",
  "choices": ["No", "Yes", "Not sure"],
  "applicant": {"cv": {"...": "..."}, "details": {"needs_sponsorship_uk": "<placeholder>", "...": "..."}}
}
```

First reply (made up to show a failure):

```json
{"answer": "Maybe"}
```

Check: `"Maybe"` is not one of the choices. Rejected, not cached.

Second request: the same user message, with this line added at the end of the user message:

```
Your previous reply was invalid. Follow the requested JSON form exactly.
```

Second reply:

```json
{"answer": "No"}
```

Check: accepted and cached. This box cost 2 requests.

### Example D: box 15, Why do you want to join us? (long text)

User message sent:

```json
{
  "question": "Why do you want to join us?",
  "choices": [],
  "applicant": {"cv": {"...": "..."}, "details": {"...": "..."}}
}
```

Reply received:

```json
{"answer": null}
```

Result: the rules answer it. If the model had returned text (up to 600 characters), it would have been typed into the box and marked as a guess for Alex to check.

---

## 6. Retries, limits and errors

| Case | What the code does | Requests |
| --- | --- | --- |
| Reply not JSON, or fails the check | `ask_json()` asks once more with the extra line | 2 |
| HTTP 5xx from OmniRoute | `_send()` waits 3 seconds and retries once | 2 HTTP attempts, each counted |
| HTTP 401/403 | Raises an error. Message: the service refused the key | 1 |
| HTTP 429 | Raises an error. Message: too many requests | 1 |
| Connection refused or timeout | Raises an error. Message: could not reach the AI service | 1 |
| Daily limit (300) reached | Raises an error. Message: daily limit reached | 0 |

When an error is raised, the rules answer that box and the run continues. The next box tries the AI again, so a refused key or a reached limit produces one error message per box, not one stop for the whole run. (Read from `ai_fill.answer()` and `ai_client`; not run.)

---

## 7. Caveats

- **Contact boxes always cost a request** if they reach the AI step, and the answer is always `null`. The rules answer them anyway. Skipping them before the AI step would save requests.
- **Multi-select boxes** get one value from the AI. Whether the engine ticks only that one, or treats the box differently, was not checked.
- **Placeholder options:** a dropdown with a first option like "Please select" would have that option sent as a choice, since only blank options and `"1"` are removed. Not checked against a real form.
- **Model choice:** `ai/account.json` sets `agy/gemini-3.5-flash-lite`. Selecting a different model in Mission Control changes this file.
- **Real data:** the real `details` and `cv` text are sent in full each time. This document uses placeholders only.
- **Not run:** no request has been made from this document. The values above are hypothetical; the template text and the rules are taken from the code.
