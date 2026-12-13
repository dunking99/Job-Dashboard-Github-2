Part 3 of 5. Work in site-scraping-scripts-v2/apply/. First fix part 2, then build
part 3, then stop.

## First: fix part 2

1. SERIOUS: resolve_fact_value invents legal answers when nothing is stored. With
   no US or EU facts it answers "Yes" to "Do you require a visa to work for the
   US/EU?" and "No" to "Are you legally authorized to work in the United States?".
   Remove EVERY default (right to work, sponsorship, countries, work permit). No
   stored fact means blank. The existing visa_sponsorship and right_to_work_uk
   keys are about the UK only. Add a test for each with an empty applicant.
2. Your tests contain a real person's name and phone number. Replace them with
   made-up ones.
3. "Are you able to work in the UK without the need for a work permit?" answers
   "No". With right to work and no sponsorship needed it is "Yes".
4. "For which countries do you have the right to work?" answers "Yes". Give the
   stored countries, or blank.
5. Questions asking for details, visa type, expiry or immigration status get a
   bare "No". Leave them blank.
6. "University / College Subject" now gets the university: it wants the subject.
   "What year did or will you graduate from university or last formal school?"
   gets the university name: it wants the graduation date.

## Part 3: find the real application page

A job from a job board usually has only the board's link. Find the employer's
application page and its platform. The code for this already exists in
resolve_portals.py: extend it, don't write a second one. Part 5 will call it when
a button is pressed, so give it one function, resolve(job, session) ->
(final_url, platform, how, error), that the command line also uses. job has site,
job_id, job_url, apply_url, raw, desc.

I've uploaded link_samples.json: real public pages saved today, since you can't
reach these sites. Each has the stored links, the redirect chain and the relevant
markup. What I saw:

- prospects: apply_url returns 200, not a redirect. The employer link is in
  data-url on the "redirect-block" element. The current code misses it.
- gradcracker: the job page has a /out/... link. That returns 200 with a
  <meta http-equiv="refresh"> holding the employer link. The current code misses it.
- gradfind: the apply link has data-anon-apply. It goes to the employer, or to
  Adzuna (then carry on with the Adzuna steps).
- workable: raw linkoutUrl is the employer link when present. No request needed.
- targetjobs: some ad.doubleclick links carry the destination inside them (decode,
  no request). Others don't and need one request.
- adzuna: both samples are 410. That is "gone".
- charityjob, jobsgopublic: the Apply control has no link in the page. Unless the
  page itself gives a link or email address, mark it as needing a browser.

Also:
- Apply by email only: platform "Email application", final_url mailto:.
- Never guess. A "how to apply" guide, a menu link or a list of jobs is not the
  application page. (My own first attempt picked guide pages on four boards.)
- load_jobs only takes Strong jobs. Keep that as the default; add --band.
- Bright Network, Milkround and eFinancialCareers need a signed-in browser: leave
  their current behaviour alone.

Rules: portals table keeps its layout, never delete rows, no new dependencies,
honest User-Agent, at least 1 s between requests, no logging in or submitting.
Tests use the saved samples with a fake session, no network. Don't commit
link_samples.json. Show real test output and say what you didn't test.
