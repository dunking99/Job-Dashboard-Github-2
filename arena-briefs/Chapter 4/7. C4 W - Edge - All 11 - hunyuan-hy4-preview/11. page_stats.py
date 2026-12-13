\"\"\"
=====================================================================
PIECE 4.11  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Page showing how my applications are going
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_stats.py --demo     |     python page_stats.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Streamlit page plus pure calculation functions. No navigation, no other piece.
# No predictions, no advice, no invented numbers.

import argparse
import datetime
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB = BASE / 'applications.sqlite'
DEMO_DB = BASE / 'applications_demo_stats.sqlite'
UNKNOWN = '_unknown_'
STAGES = ['applied', 'acknowledged', 'test', 'interview', 'offer']
RESPONSE_STATUSES = {'acknowledged', 'online_test', 'video_interview',
                     'assessment_centre', 'interview', 'offer', 'accepted', 'rejected'}


def to_date(value):
    if not value or value == UNKNOWN:
        return None
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        return None


def stage_index(status):
    if status == 'applied':
        return 0
    if status in ('acknowledged', 'rejected'):
        return 1
    if status in ('online_test', 'video_interview', 'assessment_centre'):
        return 2
    if status == 'interview':
        return 3
    if status in ('offer', 'accepted'):
        return 4
    return -1


def funnel(rows):
    applied = [r for r in rows if r.get('applied_on')]
    total = len(applied)
    counts = {stage: 0 for stage in STAGES}
    for row in applied:
        index = stage_index(row.get('status', UNKNOWN))
        for i, stage in enumerate(STAGES):
            if index >= i:
                counts[stage] += 1
    percentages = {stage: (round(counts[stage] * 100 / total, 1) if total else 0.0)
                   for stage in STAGES}
    return {'counts': counts, 'percentages': percentages, 'total': total}


def has_response(row):
    return row.get('status') in RESPONSE_STATUSES or bool(row.get('first_response_on'))


def response_rate_by_month(rows):
    out = {}
    for row in rows:
        applied_on = row.get('applied_on') or ''
        if not applied_on:
            continue
        month = str(applied_on)[:7]
        if month not in out:
            out[month] = {'applied': 0, 'responses': 0, 'rate_percent': 0.0}
        out[month]['applied'] += 1
        if has_response(row):
            out[month]['responses'] += 1
    for month, item in out.items():
        item['rate_percent'] = round(item['responses'] * 100 / item['applied'], 1) if item['applied'] else 0.0
    return out


def avg_days_to_first_response(rows):
    diffs = []
    for row in rows:
        start, end = to_date(row.get('applied_on')), to_date(row.get('first_response_on'))
        if start and end and end >= start:
            diffs.append((end - start).days)
    if not diffs:
        return None
    return round(sum(diffs) / len(diffs), 1)


def group_counts(rows, key):
    out = {}
    for row in rows:
        if not row.get('applied_on'):
            continue
        value = row.get(key) or UNKNOWN
        out[value] = out.get(value, 0) + 1
    return out


def per_week(rows):
    out = {}
    for row in rows:
        d = to_date(row.get('applied_on'))
        if not d:
            continue
        week = d.strftime('%G-W%V')
        out[week] = out.get(week, 0) + 1
    return out


def no_response(rows, today, days=21):
    t = to_date(today)
    out = []
    for row in rows:
        start = to_date(row.get('applied_on'))
        if not start or t is None:
            continue
        elapsed = (t - start).days
        if elapsed >= days and not has_response(row):
            out.append({'app_id': row.get('app_id'), 'company': row.get('company') or UNKNOWN,
                        'title': row.get('title') or UNKNOWN, 'days': elapsed})
    return out


def summary_text(rows, today):
    applied = [r for r in rows if r.get('applied_on')]
    responses = [r for r in applied if has_response(r)]
    interviews = [r for r in applied if stage_index(r.get('status', UNKNOWN)) >= 3]
    text = str(len(applied)) + ' applications, ' + str(len(responses)) + ' responses, ' + str(len(interviews)) + ' interviews'
    note = 'Percentages are not meaningful with fewer than 5 applications.' if len(applied) < 5 else ''
    return {'text': text, 'note': note, 'no_response_21_days': no_response(rows, today, 21)}


def init_schema(conn):
    # Duplicate of the small 4.6 schema plus optional stats columns.
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS applications(
        app_id INTEGER PRIMARY KEY, merged_id TEXT, company TEXT, title TEXT,
        location TEXT, apply_url TEXT, deadline TEXT, status TEXT, applied_on TEXT,
        cv_path TEXT, letter_path TEXT, next_step TEXT, next_step_date TEXT,
        recruiter_note TEXT, notes TEXT, created_on TEXT, updated_on TEXT,
        source TEXT, sector TEXT, first_response_on TEXT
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
        (1, 'm1', 'Example Bank', 'Graduate Finance Analyst', 'London', '', '', 'applied', '2026-01-05', '', '', '', '', '', '', '2026-01-05', '2026-01-05', 'ats', 'finance', ''),
        (2, 'm2', 'Example Institute', 'Policy Assistant', 'London', '', '', 'acknowledged', '2026-01-06', '', '', '', '', '', '', '2026-01-06', '2026-01-12', 'reed', 'policy', '2026-01-12'),
        (3, 'm3', 'Example Council', 'Public Policy Graduate', 'Leeds', '', '', 'online_test', '2026-01-08', '', '', '', '', '', '', '2026-01-08', '2026-01-15', 'ats', 'policy', '2026-01-15'),
        (4, 'm4', 'Example Think Tank', 'Research Assistant', 'London', '', '', 'interview', '2026-01-12', '', '', '', '', '', '', '2026-01-12', '2026-01-20', 'prospects', 'policy', '2026-01-20'),
        (5, 'm5', 'Example Consultancy', 'Graduate Analyst', 'Bristol', '', '', 'offer', '2026-01-15', '', '', '', '', '', '', '2026-01-15', '2026-01-25', UNKNOWN, UNKNOWN, '2026-01-25'),
        (6, 'm6', 'Example Charity', 'Graduate Officer', 'Manchester', '', '', 'applied', '2026-01-16', '', '', '', '', '', '', '2026-01-16', '2026-01-16', 'jooble', 'policy', ''),
    ]
    conn.executemany('''INSERT INTO applications VALUES
        (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', rows)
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
    cols = [r[1] for r in conn.execute('PRAGMA table_info(applications)')]
    rows = []
    for r in conn.execute('SELECT * FROM applications'):
        row = dict(r)
        for key in ('source', 'sector'):
            if key not in row:
                row[key] = UNKNOWN
        if 'first_response_on' not in row:
            row['first_response_on'] = ''
        rows.append(row)
    conn.close()
    return rows


def run_page():
    import streamlit as st
    # First thing drawn: the required coloured banner.
    st.warning('PIECE 4.11 | CHAPTER 4 | Page showing how my applications are going. Stand-alone piece. It is not the app. It does only this one requirement.')
    with st.expander('What this piece does / does not do'):
        st.write('Counts applications, responses, interviews, sources, sectors and weeks.')
        st.write('Shows only numbers computed from the applications table.')
        st.write('Does not predict, advise, send messages, navigate, or invent numbers.')
    path = get_db_path()
    if path == DEMO_DB:
        st.info('No applications.sqlite found. Showing fake demo data from applications_demo_stats.sqlite.')
    rows = load_rows(path)
    today = datetime.date.today().isoformat()
    f = funnel(rows)
    summary = summary_text(rows, today)
    st.info(summary['text'])
    if summary['note']:
        st.caption(summary['note'])
    st.subheader('Funnel')
    st.dataframe([{'Stage': s, 'Count': f['counts'][s], 'Percent': f['percentages'][s]} for s in STAGES],
                 width='stretch')
    st.subheader('Response rate by month applied')
    rates = response_rate_by_month(rows)
    st.dataframe([{'Month': m, 'Applied': v['applied'], 'Responses': v['responses'],
                   'Rate %': v['rate_percent']} for m, v in rates.items()], width='stretch')
    avg = avg_days_to_first_response(rows)
    st.metric('Average days to first response', 'could not tell' if avg is None else avg)
    c1, c2 = st.columns(2)
    with c1:
        st.subheader('By source')
        st.dataframe([{'Source': k, 'Applications': v} for k, v in group_counts(rows, 'source').items()],
                     width='stretch')
    with c2:
        st.subheader('By sector')
        st.dataframe([{'Sector': k, 'Applications': v} for k, v in group_counts(rows, 'sector').items()],
                     width='stretch')
    st.subheader('Applications per week')
    st.dataframe([{'Week': k, 'Applications': v} for k, v in per_week(rows).items()], width='stretch')
    st.subheader('No response for 21+ days')
    st.dataframe(summary['no_response_21_days'], width='stretch')


def demo():
    path = ensure_demo_db()
    rows = load_rows(path)
    today = '2026-02-10'
    f = funnel(rows)
    s = summary_text(rows, today)
    print('PIECE 4.11 | CHAPTER 4 | Page showing how my applications are going')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print('Fake database:', path.name, '| rows:', len(rows))
    print(s['text'])
    print('Funnel counts:', f['counts'])
    print('Funnel percentages:', f['percentages'])
    print('Response rate by month:', response_rate_by_month(rows))
    print('Average days to first response:', avg_days_to_first_response(rows))
    print('By source:', group_counts(rows, 'source'))
    print('By sector:', group_counts(rows, 'sector'))
    print('Per week:', per_week(rows))
    print('No response 21+ days:', no_response(rows, today, 21))
    print('Page command: streamlit run page_stats.py')


def selftest():
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    empty = funnel([])
    check(empty['total'] == 0, 'empty funnel total')
    check(all(v == 0 for v in empty['counts'].values()), 'empty funnel counts')
    check(all(v == 0.0 for v in empty['percentages'].values()), 'empty funnel division by zero')
    one = [{'applied_on': '2026-01-05', 'status': 'applied', 'first_response_on': ''}]
    f = funnel(one)
    check(f['total'] == 1, 'one application total')
    check(f['counts']['applied'] == 1, 'one application applied count')
    check(f['percentages']['applied'] == 100.0, 'one application percentage')
    tie = [
        {'applied_on': '2026-01-05', 'status': 'applied', 'first_response_on': ''},
        {'applied_on': '2026-01-05', 'status': 'applied', 'first_response_on': ''},
    ]
    check(funnel(tie)['counts']['applied'] == 2, 'tied applications count')
    check(response_rate_by_month([]) == {}, 'empty response rate')
    check(response_rate_by_month(one)['2026-01']['rate_percent'] == 0.0, 'zero response division safe')
    rates = response_rate_by_month([
        {'applied_on': '2026-01-05', 'status': 'acknowledged', 'first_response_on': ''},
        {'applied_on': '2026-01-06', 'status': 'applied', 'first_response_on': ''},
    ])
    check(rates['2026-01']['responses'] == 1, 'response counted beyond applied')
    check(rates['2026-01']['rate_percent'] == 50.0, 'response rate computed')
    check(avg_days_to_first_response([]) is None, 'empty average is None')
    check(avg_days_to_first_response([{'applied_on': '2026-01-01', 'first_response_on': '2026-01-11'}]) == 10.0, 'one average')
    check(avg_days_to_first_response([
        {'applied_on': '2026-01-01', 'first_response_on': '2026-01-11'},
        {'applied_on': '2026-01-02', 'first_response_on': '2026-01-12'},
    ]) == 10.0, 'tied averages')
    check(group_counts([{'applied_on': '2026-01-01'}], 'source') == {UNKNOWN: 1}, 'missing source unknown')
    check(per_week(one) == {'2026-W02': 1}, 'ISO week count')
    boundary = [{'app_id': 1, 'applied_on': '2026-01-21', 'status': 'applied',
                 'first_response_on': '', 'company': 'Example Bank', 'title': 'Analyst'}]
    check(no_response(boundary, '2026-02-10', 21) == [], '20 days not listed')
    check(len(no_response(boundary, '2026-02-11', 21)) == 1, '21 days listed')
    check(summary_text([], '2026-02-10')['text'] == '0 applications, 0 responses, 0 interviews', 'empty summary facts')
    check('not meaningful' in summary_text(one, '2026-02-10')['note'], 'small sample note')
    check(summary_text(tie, '2026-02-10')['note'] != '', 'two applications still small sample')
    path = ensure_demo_db()
    rows = load_rows(path)
    check(len(rows) == 6, 'demo rows created')
    check(all(r.get('source') is not None for r in rows), 'source column present or unknown')
    s = summary_text(rows, '2026-02-10')
    check('applications' in s['text'] and 'responses' in s['text'] and 'interviews' in s['text'], 'summary words are facts only')
    check('should' not in s['text'] and 'predict' not in s['text'], 'no advice or prediction')
    print('SELFTEST PASSED (' + str(checks) + ' checks)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.11 stand-alone statistics page')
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
            print('Run this page with: streamlit run page_stats.py')
            print('Or try: python page_stats.py --demo')
        else:
            run_page()


if __name__ == '__main__':
    main()

# Assumptions:
# - 'Response' means a status beyond applied, or a stored first_response_on date.
# - Source and sector are shown as unknown when the real applications table lacks those columns.
# - first_response_on is optional; without it the average is reported as could not tell.
