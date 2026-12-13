\"\"\"
=====================================================================
PIECE 4.6  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Log applications and their status history
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python applications_store.py --demo     |     python applications_store.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# This file owns applications.sqlite. It does not read real source job DBs.
# It never submits anything. 'applied' is only ever set by mark_applied,
# which requires a date Alex gives. No automatic function calls it.

import argparse
import datetime
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB = BASE / 'applications.sqlite'
DEMO_DB = BASE / 'applications_demo.sqlite'
UNKNOWN = '_unknown_'
STATUSES = ['preparing', 'applied', 'acknowledged', 'online_test', 'video_interview',
            'assessment_centre', 'interview', 'offer', 'accepted', 'rejected', 'withdrawn']
CLOSED = ['accepted', 'rejected', 'withdrawn']
ALLOWED = {
    'preparing': {'withdrawn'},
    'applied': {'acknowledged', 'online_test', 'video_interview', 'assessment_centre', 'interview', 'offer', 'rejected', 'withdrawn'},
    'acknowledged': {'online_test', 'video_interview', 'assessment_centre', 'interview', 'offer', 'rejected', 'withdrawn'},
    'online_test': {'video_interview', 'assessment_centre', 'interview', 'offer', 'rejected', 'withdrawn'},
    'video_interview': {'assessment_centre', 'interview', 'offer', 'rejected', 'withdrawn'},
    'assessment_centre': {'interview', 'offer', 'rejected', 'withdrawn'},
    'interview': {'offer', 'rejected', 'withdrawn'},
    'offer': {'accepted', 'rejected', 'withdrawn'},
    'accepted': set(), 'rejected': set(), 'withdrawn': set(),
}


def connect(path=None):
    conn = sqlite3.connect(str(path or DB))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn):
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS applications(
        app_id INTEGER PRIMARY KEY, merged_id TEXT, company TEXT, title TEXT,
        location TEXT, apply_url TEXT, deadline TEXT, status TEXT, applied_on TEXT,
        cv_path TEXT, letter_path TEXT, next_step TEXT, next_step_date TEXT,
        recruiter_note TEXT, notes TEXT, created_on TEXT, updated_on TEXT
    );
    CREATE TABLE IF NOT EXISTS status_history(
        app_id INTEGER, status TEXT, changed_on TEXT, note TEXT
    );
    CREATE TABLE IF NOT EXISTS prefill_events(
        app_id INTEGER, ran_on TEXT, url TEXT, report_path TEXT,
        filled_count INTEGER, ask_count INTEGER
    );
    ''')
    conn.commit()


def today_str(value=None):
    if value:
        return str(value)
    return datetime.date.today().isoformat()


def create_from_job(conn, job, today=None):
    # Snapshot of the job, so rebuilding the merged list cannot lose this row.
    merged_id = job.get('merged_id', UNKNOWN)
    existing = already_applied(conn, merged_id)
    if existing:
        return int(existing['app_id'])
    cur = conn.execute('SELECT app_id FROM applications WHERE merged_id = ?', (merged_id,))
    row = cur.fetchone()
    if row:
        return int(row['app_id'])
    day = today_str(today)
    cur = conn.execute('''INSERT INTO applications
        (merged_id, company, title, location, apply_url, deadline, status, applied_on,
         cv_path, letter_path, next_step, next_step_date, recruiter_note, notes, created_on, updated_on)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (merged_id, job.get('company', UNKNOWN), job.get('title', UNKNOWN),
         job.get('location', UNKNOWN), job.get('apply_url', UNKNOWN),
         job.get('deadline', ''), 'preparing', '', job.get('cv_path', ''),
         job.get('letter_path', ''), job.get('next_step', ''),
         job.get('next_step_date', ''), job.get('recruiter_note', ''),
         job.get('notes', ''), day, day))
    app_id = int(cur.lastrowid)
    conn.execute('INSERT INTO status_history(app_id,status,changed_on,note) VALUES (?,?,?,?)',
                 (app_id, 'preparing', day, 'Created from job snapshot'))
    conn.commit()
    return app_id


def set_status(conn, app_id, status, note='', date=None, force=False):
    if status not in STATUSES:
        raise ValueError('Unknown status: ' + str(status))
    if status == 'applied':
        # HUMAN ACTION ONLY. No automatic function is allowed to call this path.
        raise ValueError('applied can only be set by mark_applied(app_id, applied_on)')
    row = conn.execute('SELECT status FROM applications WHERE app_id = ?', (app_id,)).fetchone()
    if not row:
        raise ValueError('No application with app_id ' + str(app_id))
    current = row['status']
    if not force and status not in ALLOWED.get(current, set()):
        raise ValueError('Invalid transition: ' + current + ' -> ' + status)
    day = today_str(date)
    conn.execute('UPDATE applications SET status = ?, updated_on = ?, notes = ? WHERE app_id = ?',
                 (status, day, note, app_id))
    conn.execute('INSERT INTO status_history(app_id,status,changed_on,note) VALUES (?,?,?,?)',
                 (app_id, status, day, note))
    conn.commit()


def mark_applied(conn, app_id, applied_on, note='', date=None):
    # This is the ONLY function that sets status='applied'.
    # It requires a date Alex supplies. It is never called automatically.
    if not applied_on:
        raise ValueError('mark_applied requires a date Alex gives')
    try:
        datetime.date.fromisoformat(str(applied_on))
    except ValueError:
        raise ValueError('applied_on must be an ISO YYYY-MM-DD date')
    day = today_str(date) or applied_on
    conn.execute('UPDATE applications SET status = ?, applied_on = ?, updated_on = ?, notes = ? WHERE app_id = ?',
                 ('applied', str(applied_on), day, note, app_id))
    conn.execute('INSERT INTO status_history(app_id,status,changed_on,note) VALUES (?,?,?,?)',
                 (app_id, 'applied', str(applied_on), note))
    conn.commit()


def set_next_step(conn, app_id, text, date=None):
    conn.execute('UPDATE applications SET next_step = ?, next_step_date = ?, updated_on = ? WHERE app_id = ?',
                 (text, date or '', today_str(date), app_id))
    conn.commit()


def by_status(conn):
    rows = conn.execute('SELECT status, COUNT(*) AS n FROM applications GROUP BY status').fetchall()
    return {r['status']: int(r['n']) for r in rows}


def list_active(conn):
    marks = ','.join('?' for _ in CLOSED)
    rows = conn.execute('SELECT * FROM applications WHERE status NOT IN (' + marks + ') ORDER BY app_id', CLOSED).fetchall()
    return [dict(r) for r in rows]


def stale(conn, days=14, today=None):
    # Suggests only. It never changes a row.
    day = datetime.date.fromisoformat(today_str(today))
    out = []
    rows = conn.execute("SELECT * FROM applications WHERE status IN ('applied','acknowledged')").fetchall()
    for r in rows:
        updated = r['updated_on']
        try:
            diff = (day - datetime.date.fromisoformat(updated)).days
        except (ValueError, TypeError):
            diff = None
        if diff is None:
            out.append({'app_id': r['app_id'], 'company': r['company'], 'title': r['title'],
                        'days_since_update': None, 'suggestion': 'could not tell: update date missing'})
        elif diff >= days:
            out.append({'app_id': r['app_id'], 'company': r['company'], 'title': r['title'],
                        'days_since_update': diff, 'suggestion': 'Consider a follow-up draft after ' + str(diff) + ' days'})
    return out


def already_applied(conn, merged_id):
    row = conn.execute('SELECT * FROM applications WHERE merged_id = ? AND applied_on != ? ORDER BY app_id LIMIT 1',
                       (merged_id, '')).fetchone()
    return dict(row) if row else None


def log_prefill(conn, app_id, url, report_path, filled_count, ask_count, ran_on=None):
    # A prefill event NEVER sets status='applied'.
    conn.execute('INSERT INTO prefill_events(app_id,ran_on,url,report_path,filled_count,ask_count) VALUES (?,?,?,?,?,?)',
                 (app_id, today_str(ran_on), url, report_path, filled_count, ask_count))
    conn.commit()


SCHEMA_NOTE = 'applications, status_history, prefill_events'


def demo():
    if DEMO_DB.exists():
        DEMO_DB.unlink()
    conn = connect(DEMO_DB)
    init_db(conn)
    print('PIECE 4.6 | CHAPTER 4 | Log applications and their status history')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print('Fake database created:', DEMO_DB.name, '| tables:', SCHEMA_NOTE)
    a = create_from_job(conn, {'merged_id': 'm_demo_1', 'company': 'Example Bank',
                               'title': 'Graduate Finance Analyst', 'location': 'London',
                               'apply_url': 'https://careers.example.invalid/1',
                               'deadline': '2026-02-20'}, '2026-01-05')
    b = create_from_job(conn, {'merged_id': 'm_demo_2', 'company': 'Example Policy Institute',
                               'title': 'Graduate Policy Assistant', 'location': 'Manchester',
                               'apply_url': 'https://careers.example.invalid/2',
                               'deadline': ''}, '2026-01-06')
    c = create_from_job(conn, {'merged_id': 'm_demo_3', 'company': 'Example Council',
                               'title': 'Graduate Public Policy Officer', 'location': 'Leeds',
                               'apply_url': 'https://careers.example.invalid/3',
                               'deadline': ''}, '2026-01-02')
    mark_applied(conn, a, '2026-01-05', 'Alex pressed Submit himself')
    set_status(conn, a, 'acknowledged', 'Automated acknowledgement', '2026-01-10')
    set_status(conn, a, 'online_test', 'Test invited', '2026-01-12')
    set_next_step(conn, a, 'Complete online test', '2026-01-20')
    mark_applied(conn, c, '2026-01-02', 'Alex pressed Submit himself')
    set_status(conn, c, 'acknowledged', 'Automated acknowledgement', '2026-01-03')
    log_prefill(conn, b, 'http://127.0.0.1/clean.html', 'prefill_reports/demo.json', 4, 3, '2026-01-06')
    print('Created app ids:', a, b, c)
    print('By status:', by_status(conn))
    print('Active rows:', len(list_active(conn)))
    print('Stale suggestions on 2026-02-01:', stale(conn, 14, '2026-02-01'))
    print('History for app', a, ':')
    for row in conn.execute('SELECT status,changed_on,note FROM status_history WHERE app_id = ? ORDER BY rowid', (a,)):
        print('  ', row['changed_on'], row['status'], '|', row['note'])
    print('Prefill did not mark app', b, 'applied:', conn.execute('SELECT status FROM applications WHERE app_id = ?', (b,)).fetchone()['status'])
    conn.close()


def selftest():
    test_db = BASE / 'applications_selftest.sqlite'
    if test_db.exists():
        test_db.unlink()
    conn = connect(test_db)
    init_db(conn)
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    # Snapshot persistence: create a fake merged table, then drop it.
    conn.execute('CREATE TABLE jobs_merged(merged_id TEXT, company TEXT, title TEXT)')
    conn.execute('INSERT INTO jobs_merged VALUES (?,?,?)', ('m1', 'Example Bank', 'Graduate Analyst'))
    job = {'merged_id': 'm1', 'company': 'Example Bank', 'title': 'Graduate Analyst', 'deadline': '2026-03-01'}
    a = create_from_job(conn, job, '2026-01-01')
    conn.execute('DROP TABLE jobs_merged')
    conn.commit()
    row = conn.execute('SELECT * FROM applications WHERE app_id = ?', (a,)).fetchone()
    check(row['company'] == 'Example Bank', 'snapshot survives merged list rebuild')
    check(row['title'] == 'Graduate Analyst', 'snapshot keeps title')
    check(row['status'] == 'preparing', 'new row starts preparing')
    check(create_from_job(conn, job, '2026-01-01') == a, 'duplicate merged_id returns same app_id')
    history = [r['status'] for r in conn.execute('SELECT status FROM status_history WHERE app_id = ? ORDER BY rowid', (a,))]
    check(history == ['preparing'], 'initial history order')
    try:
        set_status(conn, a, 'offer')
        check(False, 'offer from preparing should fail')
    except ValueError:
        check(True, 'offer straight from preparing refused')
    set_status(conn, a, 'offer', 'forced by Alex', '2026-01-02', force=True)
    history = [r['status'] for r in conn.execute('SELECT status FROM status_history WHERE app_id = ? ORDER BY rowid', (a,))]
    check(history == ['preparing', 'offer'], 'history order after forced transition')
    try:
        set_status(conn, a, 'applied')
        check(False, 'set_status applied should fail')
    except ValueError:
        check(True, 'set_status cannot set applied')
    b = create_from_job(conn, {'merged_id': 'm2', 'company': 'Example Institute', 'title': 'Policy Assistant'}, '2026-01-01')
    try:
        mark_applied(conn, b, '')
        check(False, 'empty applied date should fail')
    except ValueError:
        check(True, 'mark_applied requires a date')
    mark_applied(conn, b, '2026-01-05', 'Alex pressed Submit himself')
    check(conn.execute('SELECT status FROM applications WHERE app_id = ?', (b,)).fetchone()['status'] == 'applied', 'mark_applied sets applied')
    check(already_applied(conn, 'm2') is not None, 'already_applied finds row')
    check(already_applied(conn, 'missing') is None, 'already_applied returns None for unknown')
    c = create_from_job(conn, {'merged_id': 'm3', 'company': 'Example Council', 'title': 'Policy Officer'}, '2026-01-01')
    log_prefill(conn, c, 'http://127.0.0.1/clean.html', 'report_c.json', 5, 2, '2026-01-06')
    check(conn.execute('SELECT status FROM applications WHERE app_id = ?', (c,)).fetchone()['status'] == 'preparing', 'prefill never sets applied automatically')
    log_prefill(conn, b, 'http://127.0.0.1/clean.html', 'report.json', 5, 2, '2026-01-06')
    check(conn.execute('SELECT status FROM applications WHERE app_id = ?', (b,)).fetchone()['status'] == 'applied', 'prefill never changes status')
    check(conn.execute('SELECT COUNT(*) AS n FROM prefill_events').fetchone()['n'] == 2, 'prefill events logged')
    set_next_step(conn, b, 'Online test', '2026-01-20')
    row = conn.execute('SELECT next_step,next_step_date FROM applications WHERE app_id = ?', (b,)).fetchone()
    check(row['next_step'] == 'Online test', 'next step text set')
    check(row['next_step_date'] == '2026-01-20', 'next step date set')
    counts = by_status(conn)
    check(counts.get('applied') == 1, 'by_status counts applied')
    check(counts.get('offer') == 1, 'by_status counts offer')
    set_status(conn, b, 'rejected', 'No luck', '2026-01-25')
    active_ids = [r['app_id'] for r in list_active(conn)]
    check(b not in active_ids, 'list_active hides closed')
    check(a in active_ids, 'list_active keeps offer')
    conn.execute("UPDATE applications SET updated_on = '2026-01-01' WHERE app_id = ?", (b,))
    conn.commit()
    conn.execute("UPDATE applications SET status = 'applied' WHERE app_id = ?", (b,))
    conn.commit()
    suggestions = stale(conn, 14, '2026-02-01')
    check(any(x['app_id'] == b and x['days_since_update'] == 31 for x in suggestions), 'stale detection at 31 days')
    check(all('suggestion' in x for x in suggestions), 'stale rows carry suggestions only')
    check(conn.execute('SELECT status FROM applications WHERE app_id = ?', (b,)).fetchone()['status'] == 'applied', 'stale never changes status')
    check(len(suggestions) == 1, 'one stale row in test data')
    print('SELFTEST PASSED (' + str(checks) + ' checks)')
    conn.close()
    test_db.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.6 stand-alone applications store')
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
        print('Try: python applications_store.py --demo')
        print('Or:  python applications_store.py --selftest')


if __name__ == '__main__':
    main()

# Assumptions:
# - applications.sqlite is owned by this piece; source job databases are never touched.
# - 'applied' is only set by mark_applied with a Alex-supplied ISO date.
# - stale() suggests and never updates a row.
