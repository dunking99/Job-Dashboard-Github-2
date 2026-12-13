\"\"\"
=====================================================================
PIECE 4.7  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Page showing my applications by stage
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_pipeline.py --demo     |     python page_pipeline.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Streamlit page plus pure grouping functions. No navigation, no other piece.
# Small schema helpers are duplicated here on purpose so the page runs alone.

import argparse
import datetime
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB = BASE / 'applications.sqlite'
DEMO_DB = BASE / 'applications_demo_pipeline.sqlite'
UNKNOWN = '_unknown_'
GROUPS = ['Preparing', 'Applied / Acknowledged', 'Tests and interviews', 'Offer',
          'Closed (rejected / withdrawn / accepted)']
STATUS_CHOICES = ['preparing', 'acknowledged', 'online_test', 'video_interview',
                  'assessment_centre', 'interview', 'offer', 'accepted', 'rejected', 'withdrawn']


def group_for(status):
    if status in ('preparing', '', UNKNOWN):
        return 'Preparing'
    if status in ('applied', 'acknowledged'):
        return 'Applied / Acknowledged'
    if status in ('online_test', 'video_interview', 'assessment_centre', 'interview'):
        return 'Tests and interviews'
    if status == 'offer':
        return 'Offer'
    return 'Closed (rejected / withdrawn / accepted)'


def to_date(value):
    if not value or value == UNKNOWN:
        return None
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        return None


def days_left(date, today):
    d, t = to_date(date), to_date(today)
    if d is None or t is None:
        return None
    return (d - t).days


def is_stale(updated_on, today, days=14):
    d, t = to_date(updated_on), to_date(today)
    if d is None or t is None:
        return False
    return (t - d).days >= days


def init_schema(conn):
    # Duplicate of the small 4.6 schema, deliberately not imported.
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
    ''')
    conn.commit()


def ensure_demo_db(path=DEMO_DB):
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    rows = [
        (1, 'm_demo_1', 'Example Bank', 'Graduate Finance Analyst', 'London',
         'https://careers.example.invalid/1', '2026-02-20', 'preparing', '',
         'cv_demo.txt', 'letter_demo.txt', '', '', '', 'Needs CV review', '2026-02-01', '2026-02-01'),
        (2, 'm_demo_2', 'Example Policy Institute', 'Graduate Policy Assistant', 'Manchester',
         'https://careers.example.invalid/2', '', 'applied', '2026-01-20',
         'cv_demo.txt', 'letter_demo.txt', 'Chase after test', '2026-02-12', '', '', '2026-01-20', '2026-01-20'),
        (3, 'm_demo_3', 'Example Council', 'Public Policy Graduate', 'Leeds',
         'https://careers.example.invalid/3', '2026-03-01', 'online_test', '2026-01-18',
         'cv_demo.txt', '', 'Online test', '2026-02-11', '', '', '2026-01-18', '2026-02-05'),
        (4, 'm_demo_4', 'Example Think Tank', 'Research Assistant', 'London',
         'https://careers.example.invalid/4', '', 'offer', '2026-01-10',
         'cv_demo.txt', 'letter_demo.txt', '', '', '', '', '2026-01-10', '2026-02-08'),
        (5, 'm_demo_5', 'Example Consultancy', 'Graduate Analyst', 'Bristol',
         'https://careers.example.invalid/5', '2026-01-30', 'rejected', '2026-01-05',
         'cv_demo.txt', '', '', '', '', 'No luck', '2026-01-05', '2026-01-25'),
    ]
    conn.executemany('''INSERT INTO applications
        (app_id,merged_id,company,title,location,apply_url,deadline,status,applied_on,
         cv_path,letter_path,next_step,next_step_date,recruiter_note,notes,created_on,updated_on)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', rows)
    history = [
        (1, 'preparing', '2026-02-01', 'Created'),
        (2, 'preparing', '2026-01-18', 'Created'), (2, 'applied', '2026-01-20', 'Alex pressed Submit'),
        (3, 'preparing', '2026-01-18', 'Created'), (3, 'applied', '2026-01-18', 'Alex pressed Submit'),
        (3, 'online_test', '2026-02-05', 'Test invited'),
        (4, 'preparing', '2026-01-10', 'Created'), (4, 'applied', '2026-01-10', 'Alex pressed Submit'),
        (4, 'offer', '2026-02-08', 'Offer received'),
        (5, 'preparing', '2026-01-05', 'Created'), (5, 'rejected', '2026-01-25', 'No luck'),
    ]
    conn.executemany('INSERT INTO status_history(app_id,status,changed_on,note) VALUES (?,?,?,?)', history)
    conn.commit()
    conn.close()
    return path


def get_db_path():
    if DB.exists():
        return DB
    return ensure_demo_db()


def load_rows(path):
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute('SELECT * FROM applications ORDER BY app_id')]
    conn.close()
    return rows


def history_for(path, app_id):
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute('SELECT * FROM status_history WHERE app_id = ? ORDER BY rowid', (app_id,))]
    conn.close()
    return rows


def save_status(path, app_id, status, note, today):
    if status == 'applied':
        raise ValueError('Use Mark applied with a date and confirmation instead.')
    conn = sqlite3.connect(str(path))
    conn.execute('UPDATE applications SET status = ?, notes = ?, updated_on = ? WHERE app_id = ?',
                 (status, note, today, app_id))
    conn.execute('INSERT INTO status_history(app_id,status,changed_on,note) VALUES (?,?,?,?)',
                 (app_id, status, today, note))
    conn.commit()
    conn.close()


def mark_applied_human(path, app_id, applied_on, note, today):
    # Human action only: the page requires a date and a confirm checkbox.
    if not applied_on:
        raise ValueError('A date is required.')
    conn = sqlite3.connect(str(path))
    conn.execute('UPDATE applications SET status = ?, applied_on = ?, notes = ?, updated_on = ? WHERE app_id = ?',
                 ('applied', str(applied_on), note, today, app_id))
    conn.execute('INSERT INTO status_history(app_id,status,changed_on,note) VALUES (?,?,?,?)',
                 (app_id, 'applied', str(applied_on), note))
    conn.commit()
    conn.close()


def run_page():
    import streamlit as st
    # First thing drawn: the required coloured banner.
    st.warning('PIECE 4.7 | CHAPTER 4 | Page showing my applications by stage. Stand-alone piece. It is not the app. It does only this one requirement.')
    with st.expander('What this piece does / does not do'):
        st.write('Shows application cards in five stage columns and lets Alex change status with a note.')
        st.write('Mark applied needs a date and a confirm checkbox; it is never automatic.')
        st.write('Does not navigate anywhere, fill forms, send messages, or submit applications.')
    path = get_db_path()
    if path == DEMO_DB:
        st.info('No applications.sqlite found. Showing fake demo data from applications_demo_pipeline.sqlite.')
    rows = load_rows(path)
    today = datetime.date.today().isoformat()
    text_filter = st.text_input('Filter by company, title or note', '')
    hide_closed = st.toggle('Hide closed', value=False)
    counts = {g: 0 for g in GROUPS}
    filtered = []
    for row in rows:
        group = group_for(row['status'])
        if hide_closed and group == GROUPS[-1]:
            continue
        haystack = ' '.join(str(row.get(k, '')) for k in ('company', 'title', 'notes', 'next_step')).lower()
        if text_filter and text_filter.lower() not in haystack:
            continue
        counts[group] += 1
        filtered.append(row)
    st.caption('Summary: ' + ' | '.join(g + ': ' + str(counts[g]) for g in GROUPS))
    cols = st.columns(5, gap='small')
    if 'selected_app' not in st.session_state:
        st.session_state['selected_app'] = None
    for idx, group in enumerate(GROUPS):
        with cols[idx]:
            st.subheader(group)
            for row in [r for r in filtered if group_for(r['status']) == group]:
                with st.container(border=True):
                    st.markdown('**' + str(row['company']) + '**')
                    st.caption(str(row['title']))
                    date = row.get('next_step_date') or row.get('deadline') or ''
                    left = days_left(date, today)
                    if left is None:
                        st.caption('Date: could not tell')
                    elif left < 0:
                        st.caption('Date: ' + str(date) + ' | ' + str(left) + ' days')
                    else:
                        st.caption('Date: ' + str(date) + ' | ' + str(left) + ' days left')
                    st.caption('Last update: ' + str(row.get('updated_on') or 'could not tell'))
                    if is_stale(row.get('updated_on', ''), today):
                        st.warning('STALE: 14+ days with no update')
                    current = row['status']
                    index = STATUS_CHOICES.index(current) if current in STATUS_CHOICES else 0
                    new_status = st.selectbox('Status', STATUS_CHOICES, index=index,
                                              key='status_' + str(row['app_id']))
                    note = st.text_area('Note', value=str(row.get('notes') or ''),
                                        key='note_' + str(row['app_id']), height=70)
                    if st.button('Save status', key='save_' + str(row['app_id']), width='stretch'):
                        save_status(path, row['app_id'], new_status, note, today)
                        st.success('Saved. History appended.')
                        st.rerun()
                    with st.expander('Mark applied'):
                        applied_date = st.date_input('Date applied', value=datetime.date.today(),
                                                     key='date_' + str(row['app_id']))
                        confirm = st.checkbox('I confirm Alex pressed Submit himself',
                                              key='confirm_' + str(row['app_id']))
                        if st.button('Mark applied', key='applied_' + str(row['app_id']), width='stretch'):
                            if not confirm:
                                st.error('Confirmation needed. Nothing changed.')
                            else:
                                mark_applied_human(path, row['app_id'], applied_date.isoformat(), note, today)
                                st.success('Marked applied with the date Alex gave.')
                                st.rerun()
                    if st.button('View details', key='view_' + str(row['app_id']), width='stretch'):
                        st.session_state['selected_app'] = row['app_id']
    selected = st.session_state.get('selected_app')
    if selected is not None:
        row = next((r for r in rows if r['app_id'] == selected), None)
        if row:
            st.divider()
            st.subheader('Selected application: ' + str(row['company']) + ' - ' + str(row['title']))
            st.write('Status:', row['status'], '| Applied on:', row.get('applied_on') or 'could not tell')
            st.write('Notes:', row.get('notes') or '')
            st.write('Files:', 'CV=' + str(row.get('cv_path') or '_unknown_'),
                     '| Letter=' + str(row.get('letter_path') or '_unknown_'))
            st.write('Apply link:', row.get('apply_url') or UNKNOWN)
            st.dataframe(history_for(path, selected), width='stretch')


def demo():
    path = ensure_demo_db()
    rows = load_rows(path)
    today = '2026-02-10'
    print('PIECE 4.7 | CHAPTER 4 | Page showing my applications by stage')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print('Fake database:', path.name, '| rows:', len(rows))
    counts = {g: 0 for g in GROUPS}
    for row in rows:
        counts[group_for(row['status'])] += 1
    print('Counts:', counts)
    print('days_left 2026-02-12 from', today, '=', days_left('2026-02-12', today))
    print('stale 2026-01-20 from', today, '=', is_stale('2026-01-20', today))
    print('History for app 3:', [(h['status'], h['changed_on']) for h in history_for(path, 3)])
    print('Page command: streamlit run page_pipeline.py')


def selftest():
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    check(group_for('preparing') == 'Preparing', 'preparing group')
    check(group_for('applied') == 'Applied / Acknowledged', 'applied group')
    check(group_for('acknowledged') == 'Applied / Acknowledged', 'acknowledged group')
    check(group_for('online_test') == 'Tests and interviews', 'test group')
    check(group_for('interview') == 'Tests and interviews', 'interview group')
    check(group_for('offer') == 'Offer', 'offer group')
    check(group_for('rejected') == GROUPS[-1], 'rejected closed')
    check(group_for('withdrawn') == GROUPS[-1], 'withdrawn closed')
    check(group_for(UNKNOWN) == 'Preparing', 'unknown status bucket')
    check(days_left('2026-02-13', '2026-02-10') == 3, 'days left future')
    check(days_left('2026-02-01', '2026-02-10') == -9, 'days left past')
    check(days_left('', '2026-02-10') is None, 'empty date unknown')
    check(is_stale('2026-01-27', '2026-02-10', 14) is True, '14-day boundary stale')
    check(is_stale('2026-01-28', '2026-02-10', 14) is False, '13 days not stale')
    check(is_stale('', '2026-02-10') is False, 'unknown update not stale')
    path = ensure_demo_db()
    rows = load_rows(path)
    check(len(rows) == 5, 'demo rows created')
    check(len(history_for(path, 3)) == 3, 'demo history created')
    save_status(path, 1, 'acknowledged', 'Saved in selftest', '2026-02-10')
    check(load_rows(path)[0]['status'] == 'acknowledged', 'save status works')
    check(history_for(path, 1)[-1]['status'] == 'acknowledged', 'status history appended')
    mark_applied_human(path, 1, '2026-02-10', 'Human action', '2026-02-10')
    check(load_rows(path)[0]['status'] == 'applied', 'human mark applied works')
    try:
        save_status(path, 1, 'applied', 'not allowed', '2026-02-10')
        check(False, 'save status applied should fail')
    except ValueError:
        check(True, 'save status cannot set applied')
    print('SELFTEST PASSED (' + str(checks) + ' checks)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.7 stand-alone pipeline page')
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
            print('Run this page with: streamlit run page_pipeline.py')
            print('Or try: python page_pipeline.py --demo')
        else:
            run_page()


if __name__ == '__main__':
    main()

# Assumptions:
# - An unknown status is shown in Preparing rather than invented as another column.
# - The page creates its own fake applications_demo_pipeline.sqlite when no real DB exists.
# - Status changes are simple; full transition validation belongs to piece 4.6.
