Don't ask me questions. Still part 1 only. Your result has zero dropdowns, and that is wrong. I checked with a few read-only requests from my machine:

1. **Greenhouse works and is full of dropdowns.** `GET https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{id}?questions=true` on four live adverts returned 7, 18, 2 and 3 select questions.
2. **EU Greenhouse uses that same API host.** `boards-api.eu.greenhouse.io` does not exist; that was your DNS error.
3. **Your parser misses nested sections.** `compliance` is a list of `{..., "questions": [...]}`. `demographic_questions` is `{"questions": [...]}`, where I expect options under `answer_options` (check this on a real response).
4. **Lever: you read the advert page, not the form.** `{job_url}/apply` is public server-rendered HTML with dozens of radio and checkbox inputs, some `<select>`s, and custom question cards described in hidden `baseTemplate` JSON. Parse all of them, one row per question, not per input.
5. **Ashby forms are public.** This read-only POST returned the form, including option lists (`selectableValues`):
   `POST https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting`
   `query ApiJobPosting($o: String!, $j: String!) { jobPosting(organizationHostedJobsPageName: $o, jobPostingId: $j) { applicationForm { sections { fieldEntries { field } } } surveyForms { sections { fieldEntries { field } } } } }`
   `o` is the company part of the advert link and `j` the id. A `jobPosting` of null means the advert has gone: try the next one.
6. **Gone adverts must not use up the sample.** Many links are old. Keep trying other companies until you have 10 forms actually read per portal.
7. **Workable, SmartRecruiters and Workday:** I have not solved these. Look at what the real application page requests in a browser (network traffic) before concluding it needs a sign-in. For Workable, a plain GET of the `jobs.workable.com/view/...` page showed me no shortcode. For Workday's 429, slow down and retry once later; do not work around a block.

A portal counts as done only when dropdowns from real adverts are in `wordings.sqlite`. Show a table per portal: forms read, dropdowns stored, and 3 example questions with their options. Add a test for each bug above. Give me the files to download again.
