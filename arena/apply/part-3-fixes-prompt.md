I reviewed commit 966941e against real data. Your tests pass, but these are wrong.
Fix only these, add a test for each that fails without the fix, then stop.

All with right_to_work_uk="Yes", visa_sponsorship="No":

1. SERIOUS: "Will you require our company to sponsor you to obtain, maintain or
   extend current or future employment/work authorization?" answers "Yes". It must
   be "No". Same for "Will you require the company to sponsor you for work
   authorization?". Check every wording of "will/do you require X to sponsor you".
   Keep "Can you confirm you can work in the UK without requiring us to sponsor
   you?" as "Yes".
2. SERIOUS: Workable jobs now get a company logo image as the application link
   (https://workablehr.s3.amazonaws.com/uploads/account/logo/<n>/logo). This hit 45
   of my jobs, which had a correct jobs.workable.com/view/... link before. Without a
   linkoutUrl, keep the jobs.workable.com/view link, platform Workable. Never
   return an image or other file as an application page.
3. "For which countries do you have the right to work?" still answers "Yes", and
   "For which country/countries do you possess the right to work, without
   requiring company sponsorship?" answers "No". Stored countries, or blank.
4. "What is your visa status for the country the role is based in?" and "Please
   provide visa status and expiration if applicable." still answer "No". Blank.
5. "What year did you graduate high school?" gets the university graduation date.
   Blank.
