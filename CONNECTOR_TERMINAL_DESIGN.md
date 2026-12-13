# Terminal question flow for a connector: the idea (not a template)

Optional reference. Use it only when Alex asks for this style of connector. Every site is different; take the idea, not the details.

## 1. The idea in one paragraph
Alex wants to run `python <site>.py` with nothing after it and be **asked what he wants**, instead of remembering options. The script asks a few questions, one at a time, using the **site's own filters and sort options**. Where the site shows a count next to each choice, the script shows the same count, fetched live, so Alex can see what he'll get before he scrapes it. Then it scrapes and prints **which jobs** it found, so he can compare them with what he sees on the website.

## 2. What to build (the behaviour)
| Piece | What it does |
| --- | --- |
| Trigger | Questions only when run with no options, in a terminal. Any option on the command line skips them. Anything not a terminal (the dashboard) never gets asked, and uses a safe default. |
| Questions | One per control the site really has (search box, each filter dropdown, sort menu). Same order and names as the site. |
| Choice lists | Numbered. Pick one or several (`1,3`), or Enter = no filter / all. Bad input asks again, never crashes. |
| Live counts | If the site shows counts per choice, show them, and refresh them after each answer so they reflect the choices so far. |
| Long lists | If a list is too long to print (hundreds of values), ask Alex to type part of a name and show only the matches. |
| Total | Before scraping, say how many results match his choices. |
| Sort | Offer the site's own sort options, in the site's wording. Say plainly if one is unstable (e.g. a random order that can miss or repeat jobs on big pulls). |
| How much | A number of jobs, or Enter for all. Do not ask for "pages" (a page size is the script's own choice, not meaningful to him). |
| Output | One line per job as it is scraped: number, new/refreshed, title, company. A final `Summary:` line. |

## 3. What is different on every site (find out, don't assume)
- **Which filters exist.** Some sites have role type, location, sector, employer; others have salary, contract type, remote, date posted, or none.
- **Which sort options exist and what they are called.** Never assume "latest" means the same thing as an internal field with a similar name.
- **Whether counts exist at all.** Some sites show no counts. Then skip live counts; do not invent them.
- **Whether counts react to choices.** Check; do not assume.
- **How the site returns filter choices.** Might be a list inside the response, a separate request, or only in the page HTML.
- **How long each list is**, and whether the dropdown the user sees is shorter than the data (hidden sub-categories).
- **How the site orders each list on screen** (A-Z, by count, other). Copy the site's order so Alex can compare side by side.
- **Whether the site needs a real browser or has a login.** Then the question flow may still apply, but the fetching follows the existing rules in CLAUDE.md.

## 4. How to find those things (do this before writing code)
1. Open the site's search page in Alex's Chrome. Note every control: filters, sort menu, search box.
2. Watch what each control sends (DevTools network tab, or the Chrome tools). Write down the exact request or URL for each filter and each sort. Do not guess names from the labels.
3. Make one request from the script that mirrors it. Check the numbers match what the site shows on screen for the same choices (e.g. the count next to a filter value, with and without another filter on).
4. Check the script's first 5 jobs against the site's first 5 for each sort. Note anything the site adds that the script does not (e.g. pinned or sponsored jobs at the top).

## 5. Rules to keep (these held up in practice)
- **Verify against the site, don't trust names.** A sort or field with a similar name can be a different thing. Compare real results.
- **Show only what the site shows.** If the data has more categories than the dropdown, copy the dropdown.
- **Exact values.** Send filter values exactly as the site gives them (case, `&`, trailing spaces). Take them from the site's own list, never type them.
- **Don't ask more than the site can do.** No question for a control the site lacks.
- **One request per question is fine**, but keep delays sane and stop on a block (exit 2), as in the connector conventions.
- **Never crash on input.** Blank, wrong number, Ctrl+C all handled.
- **Test the questions with scripted answers**, and say honestly that it has not been typed live if it has not.
- **Record in `CONNECTOR_SPECS.md`** what was observed (and when) versus assumed.

## 6. Do not
- Do not copy another site's questions, field names, sector lists or sort names into a new site. Each one is built from that site's own controls.
- Do not add controls "for consistency" that the site doesn't have.
- Do not hard-code a list of choices if the site provides it live. Hard-code only when the site shows fewer than the data holds, and then say why in a comment and in the spec.

## 7. Existing example (one implementation, not a model)
`site-scraping-scripts/targetjobs/targetjobs.py` was built this way (see its spec section 1.11 for what was observed). Look at it to see how the pieces fit, but build each new site from that site's own controls.
