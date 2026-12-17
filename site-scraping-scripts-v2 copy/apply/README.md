# Database placeholders: apply

These hold the records for the application-filling tools. They are placeholders: the real files stay on the owner's computer.

**apply.sqlite**
- What it is: the job list and form questions for the application-filling tool.
- What's in it: a `jobs` table (1,628 rows), a `questions` table (9,500 rows) and an `answers` table (empty).
- Used by `apply.py` and `desk.py`.
- Live file: about 4.6 MB.

**desk.sqlite**
- What it is: the working queue and drafts for the application desk.
- What's in it: a `queue` table (5,904 rows), a `drafts` table (69 rows), and `track` and `events` tables (empty).
- Used by `desk.py`.
- Live file: about 3.4 MB.

**portals.sqlite**
- What it is: a record of which application portal each job's link leads to.
- What's in it: a `portals` table with 3,164 rows (board URL, final URL, platform and any error).
- Used by `apply.py`, `desk.py`, `resolve_portals.py` and `fillers/__init__.py`.
- Live file: about 1.3 MB.
