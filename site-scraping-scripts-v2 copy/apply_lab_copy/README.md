# Apply Lab

A page for refining the "one AI message per page" fill, apart from the Apply Desk. Port 8540.
Start: `cd apply_lab && ../../venv-mac/bin/python -u server.py`, then open http://127.0.0.1:8540

## Copied (edit these)
| File | Copied from | Changes |
| --- | --- | --- |
| `live_view.py` (between the two markers) | `apply/link_test.py` lines 71-203 and 260-303 | URLs renamed `/test-*` to `/lab-*`. Nothing else. |
| `lab.css` | `apply/desk.py` CSS | Font-face lines removed. |
| `lab_ai.py` | `apply/ai_fill.py` | Rewritten: numbered list, one message per page, reply keyed by number, exact-match check. |

## New
`server.py` (the page, routes copied from the Desk's `/test-frame` and `/test-input`), `about_me.md` (section 1 of the
AI message; seeded from your stored profile; edit it), and `start_session`/`end_session`/`open_link` at the bottom of
`live_view.py`.

## Imported from the real `apply/` (not copied)
`apply` (Chrome 9224, `platform_of`, `load_me`), `fillers.engine` (`scan`, `fill_field`, `find_next`, ...), the platform
modules (Workday `start`), `keychain`, and `ai/ai_client.py` (same key, daily limit and log). The page lists each one.

## Notes
- `lab_ai.py` is not named `ai_fill.py` because `apply/ai_fill.py` would shadow it.
- The lab asks the AI with the saved-answer cache off, so every send is a real, logged request.

## The flow (steps 5-6)
`flow.py` holds one function per button on the page: Scan page, Script fill, Ask AI, Type AI answers. They use the real
`engine.scan`, `engine.fill_page` (script mode), `engine.fill_field`, `engine.read_box_value` (imported, not copied).
Only the boxes the script left empty go to `lab_ai`. Declarations, signatures, cover letters and file uploads are never sent.
Nothing presses Next, Submit or Apply. The tab used is the most recently used one in the apply Chrome.
Tested on `apply/tests/fake_forms/generic.html` with a fake AI: 5 of 6 boxes filled by the script, the 6th went to the "AI" and was typed in.
Not yet done: a "Start application" button (Workday's Apply click), and a real AI request.
