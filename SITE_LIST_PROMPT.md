# Prompt to give each AI

Paste everything below the line. Fill in THEME or delete that line.

---

## The project

I'm building a personal job dashboard for the UK. It pulls job listings and
job-related information from as many sources as possible into one searchable
place, so I don't have to check dozens of sites by hand. I will write a
connector (API client, scraper, RSS/feed reader, or email-alert parser) for
each source I choose, so how a source can be accessed matters as much as what
it contains.

THEME (optional): <leave blank for no focus, or a few words, e.g. "Graduate", "Politics", "Policy">
If a theme is given, let it steer what you search for and rank highly. If it
is blank, cover the whole UK job market broadly.

## Your task

Help me build the list of sources. Work in three stages.

1. **Research first.** Search thoroughly before writing anything. Don't rely
   on memory alone. Look for the sources people actually use and ones they
   overlook: big boards, niche boards, employer career pages, sector
   bodies, government and public-sector portals, aggregators, APIs, RSS and
   Atom feeds, email newsletters and alerts, news and blogs that announce
   vacancies, communities, and anything else that surfaces jobs.
2. **Choose the categories yourself.** I'm giving you no categories. Decide
   what types of source exist and how to group them, based on your research.
   Name and describe each category, and say briefly why you split it that way.
3. **Fill every category with as many sources as you can find**, ranked from
   most to least recommended within the category.

## For each source, give

- Name
- URL (only one you have actually opened or seen in your search results)
- Rank within its category
- What it offers, in one line
- How I could get its data: official API / RSS or feed / email alert /
  scrapeable HTML / login or app only / no practical access
- Cost and restrictions, if known (free key, paid, terms of service, bot
  blocking)
- Rough size or volume, if known
- Why it is ranked where it is

## Rules

- **Do not invent sources or links.** Mark anything you couldn't verify as
  "unverified". A shorter honest list beats a longer padded one.
- Cover RSS, feeds, newsletters and news-style sources as well as job boards.
- Be exhaustive rather than selective. I will filter later.
- Give a short list at the end of sources you found but excluded, with the
  reason.
- Output as Markdown: one section per category, one table per section.
