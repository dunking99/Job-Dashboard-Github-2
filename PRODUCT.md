# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Local web app: Python server (Flask) + plain HTML/CSS/JS, started from one .bat file. Confirmed by the user 10 Nov 2026. Reads the existing per-source sqlite `jobs` table (`site-scraping-scripts/brightnetwork/brightnetwork.sqlite`).

## Users

Alex, a UK graduate looking for finance and politics/public-policy jobs. Not a professional developer. Sits down at a computer to skim hundreds of jobs quickly, open a description beside the list, and shortlist a few.

## Product Purpose

Chapter 2 of a four-chapter personal job pipeline: browse the collected list, read descriptions, shortlist. Later chapters add tailoring a CV per job and tracking applications (never submitting). Built first on Bright Network (4,036 jobs), then widened to every site, so it must read the shared 12-column `jobs` table with a `site` field and never assume Bright Network-specific fields.

## Positioning

A personal tool for one person's own job search, built around a very large collected list rather than one site's search box.

## Operating Context

Windows 11 desktop, Chrome. Data fields: title, company, location, salary, posted_date, closing_date, job_url, apply_url, description. Missing values are stored as `_unknown_` and are common (2,451 Bright Network jobs have a rolling deadline, 3,971 have no posted date, 502 no company, 48 no description).

## Capabilities and Constraints

- List with search, sort, filters, click-through to full description in a side panel, shortlist (later page).
- Missing values show as blank, never as an error.
- Shortlist data lives in its own file keyed on site + job_id.
- Must not hard-code Bright Network; site is a filter.
- Alex wants short plain labels, no jargon.

## Brand Commitments

Alex explicitly rejects a dark interface. Wants it colourful, creative, a mix; not basic default dashboard styling.

## Evidence on Alex's Data

Real data only: `brightnetwork.sqlite`. No invented jobs, counts or claims.

## Product Principles

1. Scan first: the list must be fast to skim.
2. Honest about gaps: unknown is shown as unknown.
3. One site today, every site tomorrow.
4. Plain words for a non-developer.
