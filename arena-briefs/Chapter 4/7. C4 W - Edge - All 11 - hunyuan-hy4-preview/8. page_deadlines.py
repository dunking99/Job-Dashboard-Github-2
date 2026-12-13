\"\"\"
=====================================================================
PIECE 4.8  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Page showing deadlines and next steps
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_deadlines.py --demo     |     python page_deadlines.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Streamlit page plus pure date helpers. No navigation, no other piece.
# Reads shortlist.sqlite and applications.sqlite; fake demo copies when absent.

import argparse
import datetime
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
SHORTLIST_DB = BASE / 'shortlist.sqlite'
APPS_DB = BASE / 'applications.sqlite'
SHORTLIST_DEMO = BASE / 'shortlist_demo_deadlines.sqlite'
APPS_DEMO = BASE / 'applications_demo_deadlines.sqlite'
UNKNOWN = '_unknown_'
SECTIONS = ['Overdue', 'Today', 'This week', 'This month', 'Later', 'No date']


def to_date(value):
    if not value or value == UNKNOWN:
        return None
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        return None


def bucket(date, today):
    d, t = to_date(date), to_date(today)
    if d is None or t is None:
        return 'No date'
    delta = (d - t).days
    if delta < 0:
        return 'Overdue'
    if delta == 0:
        return 'Today'
    if delta <= 7:
        return 'This week'
    if delta <= 30 or (d.year == t.year and d.month == t.month):
        return 'This month'
    return 'Later'


def apply_by(deadline, lead):
    d = to_date(deadline)
    if d is None:
        return ''
    try:
        days = int(lead)
    except (ValueError, TypeError):
        return ''
    return (d - datetime.timedelta(days=days)).isoformat()


def days_left(date, today):
    d, t = to_date(date), to_date(today)
    if d is None or t is None:
        return None
    return (d - t).days


def ensure_demo_dbs():
    for path in (SHORTLIST_DEMO, APPS_DEMO):
        if path.exists():
            path.unlink()
    short = sqlite3.connect(str(SHORTLIST_DEMO))
    short.execute('''CREATE TABLE shortlist(
        merged_id TEXT, company TEXT, title TEXT, closing_date TEXT,
        first_seen TEXT, apply_url TEXT, readiness_summary TEXT, applied_on TEXT)''')
    short.executemany('''INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?)''', [
        ('s1', 'Example Bank', 'Graduate Finance Analyst', '2026-02-10', '2026-02-01',
         'https://careers.example.invalid/1', 'Ready: no blocking checks; 1 warning.', ''),
        ('s2', 'Example Institute', 'Policy Assistant', '2026-02-12', '2026-02-01',
         'https://careers.example.invalid/2', 'Not ready: 1 blocking check.', ''),
        ('s3', 'Example Council', 'Public Policy Graduate', '', '2026-01-20',
         'https://careers.example.invalid/3', '', ''),
        ('s4', 'Example Think Tank', 'Research Assistant', '2026-03-20', '2026-02-01',
         'https://careers.example.invalid/4', '', ''),
        ('s5', 'Example Charity', 'Graduate Officer', '2026-02-08', '2026-01-20',
         'https://careers.example.invalid/5', '', ''),
    ])
    short.commit()
    short.close()
    apps = sqlite3.connect(str(APPS_DEMO))
    apps.execute('''CREATE TABLE applications(
        app_id INTEGER, company TEXT, title TEXT, deadline TEXT, status TEXT,
        next_step TEXT, next_step_date TEXT, applied_on TEXT)''')
    apps.executemany('''INSERT INTO applications VALUES (?,?,?,?,?,?,?,?)''', [
        (1, 'Example Bank', 'Graduate Finance Analyst', '2026-02-20', 'online_test',
         'Complete online test', '2026-02-11', '2026-01-20'),
        (2, 'Example Council', 'Public Policy Graduate', '', 'interview',
         'Interview', '2026-03-05', '2026-01-18'),
        (3, 'Example Consultancy', 'Graduate Analyst', '', 'acknowledged',
         '', '', '2026-01-10'),
    ])
    apps.commit()
    apps.close()
    return SHORTLIST_DEMO, APPS_DEMO


def get_paths():
    if SHORTLIST_DB.exists() and APPS_DB.exists():
        return SHORTLIST_DB, APPS_DB
    return ensure_demo_dbs()


def collect_rows(shortlist_path, apps_path, today, lead=3):
    rows = []
    short = sqlite3.connect(str(shortlist_path))
    short.row_factory = sqlite3.Row
    for r in short.execute('SELECT * FROM shortlist'):
        if r['applied_on']:
            continue
        date = r['closing_date'] or ''
        note = r['readiness_summary'] or ''
        if not date:
            first = to_date(r['first_seen'])
            now = to_date(today)
            if first and now and (now - first).days > 14:
                note = (note + ' | may close early; apply soon').strip(' |')
            elif not first:
                note = (note + ' | could not tell when first seen').strip(' |')
        rows.append({
            'type': 'Application deadline', 'company': r['company'], 'title': r['title'],
            'date': date, 'bucket': bucket(date, today), 'days_left': days_left(date, today),
            'apply_by': apply_by(date, lead),
            'next': 'Apply by ' + apply_by(date, lead) if apply_by(date, lead) else 'No dated apply-by target',
            'note': note, 'link': r['apply_url'] or UNKNOWN,
        })
    short.close()
    apps = sqlite3.connect(str(apps_path))
    apps.row_factory = sqlite3.Row
    for r in apps.execute('SELECT * FROM applications'):
        date = r['next_step_date'] or ''
        if not date:
            continue
        rows.append({
            'type': 'Next step', 'company': r['company'], 'title': r['title'],
            'date': date, 'bucket': bucket(date, today), 'days_left': days_left(date, today),
            'apply_by': '', 'next': r['next_step'] or 'could not tell',
            'note': 'Status: ' + str(r['status']), 'link': UNKNOWN,
        })
    apps.close()
    rows.sort(key=lambda x: (x['date'] == '', x['date'] or '9999-12-31', x['company']))
    return rows


def due_within_48_hours(rows, today):
    out = []
    for row in rows:
        left = days_left(row['date'], today)
        if left is not None and 0 <= left <= 2:
            out.append(row)
    return out


def run_page():
    import streamlit as st
    # First thing drawn: the required coloured banner.
    st.warning('PIECE 4.8 | CHAPTER 4 | Page showing deadlines and next steps. Stand-alone piece. It is not the app. It does only this one requirement.')
    with st.expander('What this piece does / does not do'):
        st.write('Lists application deadlines and application next steps in date order.')
        st.write('Shows an Apply by date using a lead time Alex sets, default 3 days.')
        st.write('Does not apply, send reminders, navigate, or invent missing dates.')
    shortlist_path, apps_path = get_paths()
    if shortlist_path == SHORTLIST_DEMO:
        st.info('No real shortlist.sqlite / applications.sqlite pair found. Showing fake demo data.')
    today = datetime.date.today().isoformat()
    lead = st.number_input('Apply-by lead time in days', min_value=0, max_value=30, value=3)
    types = st.multiselect('Filter by type', ['Application deadline', 'Next step'],
                           default=['Application deadline', 'Next step'])
    rows = [r for r in collect_rows(shortlist_path, apps_path, today, lead) if r['type'] in types]
    soon = due_within_48_hours(rows, today)
    if soon:
        st.error('Due within 48 hours: ' + str(len(soon)) + ' item(s). Nothing is done automatically.')
    for section in SECTIONS:
        part = [r for r in rows if r['bucket'] == section]
        if not part:
            continue
        if section == 'Overdue':
            st.error(section)
        elif section == 'Today':
            st.success(section)
        else:
            st.subheader(section)
        display = []
        for r in part:
            icon = '⏰' if r['type'] == 'Application deadline' else '📌'
            display.append({
                'Type': icon + ' ' + r['type'], 'Company': r['company'], 'Title': r['title'],
                'Date': r['date'] or 'No date',
                'Days left': r['days_left'] if r['days_left'] is not None else 'could not tell',
                'Apply by': r['apply_by'] or '',
                'What to do next': r['next'], 'Note': r['note'],
            })
        st.dataframe(display, width='stretch')


def demo():
    shortlist_path, apps_path = ensure_demo_dbs()
    today = '2026-02-10'
    rows = collect_rows(shortlist_path, apps_path, today, 3)
    print('PIECE 4.8 | CHAPTER 4 | Page showing deadlines and next steps')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print('Fake databases:', shortlist_path.name, 'and', apps_path.name)
    print('Today:', today, '| rows:', len(rows))
    for r in rows:
        print(r['bucket'], '|', r['type'], '|', r['company'], '|', r['date'] or 'No date',
              '| days left:', r['days_left'], '| apply by:', r['apply_by'] or '', '|', r['note'])
    print('Due within 48 hours:', len(due_within_48_hours(rows, today)))
    print('Page command: streamlit run page_deadlines.py')


def selftest():
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    today = '2026-02-10'
    check(bucket('', today) == 'No date', 'empty date bucket')
    check(bucket(UNKNOWN, today) == 'No date', 'unknown date bucket')
    check(bucket('2026-02-09', today) == 'Overdue', 'past date overdue')
    check(bucket('2026-02-10', today) == 'Today', 'today bucket')
    check(bucket('2026-02-11', today) == 'This week', 'tomorrow this week')
    check(bucket('2026-02-17', today) == 'This week', 'seven days this week')
    check(bucket('2026-02-18', today) == 'This month', 'eight days this month')
    check(bucket('2026-03-10', today) == 'This month', 'within 30 days this month')
    check(bucket('2026-04-10', today) == 'Later', 'later bucket')
    check(bucket('2024-02-29', '2024-02-28') == 'This week', 'leap day bucket')
    check(apply_by('2024-03-01', 3) == '2024-02-27', 'leap-day apply by')
    check(apply_by('', 3) == '', 'empty deadline apply by')
    check(apply_by('2026-02-10', 0) == '2026-02-10', 'zero lead time')
    check(days_left('2026-02-11', today) == 1, 'days left one')
    check(days_left('', today) is None, 'empty days left')
    shortlist_path, apps_path = ensure_demo_dbs()
    rows = collect_rows(shortlist_path, apps_path, today, 3)
    dates = [r['date'] for r in rows]
    check(dates == sorted(dates, key=lambda x: (x == '', x or '9999-12-31')), 'rows sorted by date')
    check(any(r['bucket'] == 'No date' and 'may close early' in r['note'] for r in rows), 'rolling deadline note')
    check(any(r['type'] == 'Next step' for r in rows), 'next steps included')
    check(len(due_within_48_hours(rows, today)) >= 2, '48-hour banner count')
    print('SELFTEST PASSED (' + str(checks) + ' checks)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.8 stand-alone deadlines page')
    ap.add_argument('--demo', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()
    if args.demo:
        demo()
    elif args.selftest:
        try:
            selftest()
        except AssertionError as exc:
            print('SELFTEST FAILED:', exc)
            raise
    else:
        try:
            import streamlit  # noqa: F401
        except ImportError:
            print('Run this page with: streamlit run page_deadlines.py')
            print('Or try: python page_deadlines.py --demo')
        else:
            run_page()


if __name__ == '__main__':
    main()

# Assumptions:
# - 'This month' means within 30 days or the same calendar month, whichever is simpler.
# - A rolling deadline with empty closing_date goes to No date; no date is invented.
# - 48 hours is treated as 0, 1 or 2 whole days left.
