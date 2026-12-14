"""An invented person for tests and the demo seeder. Nothing here comes from anyone's real files."""
CV = {
    "header": {"name": "Morgan Ellery", "location": "Leeds, UK", "phone": "+44 7700 900555", "email": "morgan.ellery@example.invalid", "linkedin": "linkedin.com/in/morganellery-demo"},
    "summaries": {
        "finance": "Economics graduate with a keen interest in corporate finance, financial modelling and markets, with Excel and Python experience from coursework and a placement.",
        "policy": "Politics and economics graduate focused on public policy, evidence-based briefings and parliamentary research, with experience writing for non-specialist readers.",
        "consulting": "Analytical graduate who enjoys structuring ambiguous problems, working with clients and turning data into clear recommendations.",
        "research": "Graduate researcher with experience designing surveys, cleaning data and reporting findings clearly.",
        "technology": "Graduate who builds small data tools in Python and SQL and likes making messy information easy to use.",
        "security": "Graduate with a background in risk, resilience and international security studies and a practical approach to analysis.",
    },
    "sections": [
        {"title": "Education", "reorder": False, "items": [
            {"org": "University of Testford", "role": "BA (Hons) Economics with Politics, 2:1", "place": "Testford", "dates": "2022 - 2025",
             "bullets": [["Dissertation on housing affordability in northern English cities, mark 68."], ["Modules included Econometrics, Public Economics and Comparative Politics."]]},
            {"org": "Northfield Sixth Form College", "role": "A Levels: Maths, Economics, History", "place": "Leeds", "dates": "2020 - 2022", "bullets": []}]},
        {"title": "Experience", "reorder": False, "items": [
            {"org": "Brightwater Advisory", "role": "Summer Analyst", "place": "Leeds", "dates": "Jul - Sep 2024",
             "bullets": [["Built an Excel model comparing 5 funding options for a regional client."], ["Presented findings to a client team of 8 people."], ["Cleaned 12,000 rows of survey data in Python before analysis."]]},
            {"org": "Calder Valley Council", "role": "Policy Intern", "place": "Halifax", "dates": "Jun - Aug 2023",
             "bullets": [["Wrote two briefing notes on local transport policy for senior officers."], ["Summarised 40 consultation responses into a one-page report."]]},
            {"org": "The Corner Cafe", "role": "Team Member", "place": "Leeds", "dates": "2021 - 2022", "bullets": [["Handled cash and opened the shop independently on weekends."]]}]},
        {"title": "Projects & Publications", "reorder": True, "items": [
            {"org": "Council Spending Explorer", "role": "Independent project", "place": "", "dates": "2024",
             "bullets": [["Built a Python tool that charts council spending by category for 20 councils.", "Built a Python tool charting council spending for 20 councils."]]},
            {"org": "Testford Economics Review", "role": "Student journal", "place": "", "dates": "2024", "bullets": [["Published an article on the effect of bus fares on commuting."]]}]},
    ],
    "skills": [{"label": "Technical", "variants": ["Python, SQL, Excel, Tableau"]}, {"label": "Languages", "variants": ["English (native), Spanish (conversational)"]}],
}
PROFILE_MD = """# Morgan Ellery: master profile

Markers: **CONFLICT** = the versions say different things, **CONFIRM** = must be checked before it is used.

## 3. Education
**University of Testford**: BA (Hons) Economics with Politics, 2:1, 2022 to 2025
- Dissertation on housing affordability in northern English cities, mark 68.
- **CONFLICT, dissertation mark.** V1 says "dissertation mark 68" and V2 says "dissertation mark 71". CONFIRM which is right.

## 4. Experience
**Brightwater Advisory**: Summer Analyst, Jul to Sep 2024
- Built an Excel model comparing 5 funding options for a regional client.
- Led a workshop for 30 attendees [V2 only]. CONFIRM.
**Calder Valley Council**: Policy Intern
- Wrote two briefing notes on local transport policy for senior officers.
"""
APPLICANT = {"first_name": "Morgan", "last_name": "Ellery", "email": "morgan.ellery@example.invalid", "phone": "+44 7700 900555",
             "linkedin": "linkedin.com/in/morganellery-demo", "city": "Leeds", "country": "United Kingdom", "school": "University of Testford",
             "degree": "BA (Hons)", "field_of_study": "Economics with Politics", "grade": "2:1", "graduation_month_year": "July 2025",
             "right_to_work_uk": "Yes", "needs_sponsorship_uk": "No", "visa_sponsorship": "No", "nationality": "British", "available_from": "2026-09-01",
             "heard_about": "Online job board", "gender": "Prefer not to say"}
