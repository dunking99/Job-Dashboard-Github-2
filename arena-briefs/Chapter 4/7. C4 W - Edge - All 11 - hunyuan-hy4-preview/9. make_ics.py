\"\"\"
=====================================================================
PIECE 4.9  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Make a calendar file from deadlines and next steps
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python make_ics.py --demo     |     python make_ics.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Pure iCalendar builder plus a small command line writer.
# Real databases are opened read-only. No browser, no network, no other piece.

import argparse
import datetime
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / 'deadlines.ics'
DEMO_OUT = BASE / 'deadlines_demo.ics'
APP_DB = BASE / 'applications.sqlite'
SHORTLIST_DB = BASE / 'shortlist.sqlite'
UNKNOWN = '_unknown_'
BS = chr(92)
CR = chr(13)
LF = chr(10)
CRLF = CR + LF


def esc(text):
    # RFC 5545 escaping: backslash, semicolon, comma, then newline.
    s = str(text or '')
    s = s.replace(BS, BS + BS)
    s = s.replace(';', BS + ';')
    s = s.replace(',', BS + ',')
    s = s.replace(CR + LF, LF).replace(CR, LF).replace(LF, BS + 'n')
    return s


def fold(line):
    # Fold at 75 octets. Continuation lines start with one space.
    if len(line.encode('utf-8')) <= 75:
        return [line]
    parts = []
    current = ''
    used = 0
    for ch in line:
        size = len(ch.encode('utf-8'))
        if used + size > 75:
            parts.append(current)
            current = ' ' + ch
            used = 1 + size
        else:
            current += ch
            used += size
    parts.append(current)
    return parts


def timed_dtstart(date, time_text):
    compact = str(time_text).replace(':', '')
    if len(compact) == 4:
        compact = compact + '00'
    if len(compact) != 6:
        return None, None
    try:
        start = datetime.datetime.fromisoformat(date + 'T' + compact[:2] + ':' + compact[2:4] + ':' + compact[4:6])
    except ValueError:
        return None, None
    end = start + datetime.timedelta(hours=1)
    return start.strftime('%Y%m%dT%H%M%S'), end.strftime('%Y%m%dT%H%M%S')


def build_ics(events):
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0',
             'PRODID:-//Alex Job Finder//Chapter 4.9//EN',
             'CALSCALE:GREGORIAN']
    stamp = datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    for event in events:
        date = str(event.get('date') or '')
        if not date:
            continue  # No date is invented for rolling deadlines.
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            continue
        eid = str(event.get('id') or UNKNOWN)
        typ = str(event.get('type') or 'event')
        company = str(event.get('company') or UNKNOWN)
        title = str(event.get('title') or UNKNOWN)
        link = str(event.get('link') or UNKNOWN)
        note = str(event.get('note') or '')
        uid = eid + '-' + typ + '@jobfinder.invalid'
        summary = typ.replace('_', ' ').title() + ': ' + company + ' - ' + title
        desc_parts = ['Company: ' + company, 'Title: ' + title, 'Link: ' + link, 'Note: ' + note]
        time_text = event.get('time')
        if time_text:
            desc_parts.append('Timed event uses floating local time; no timezone.')
        description = ', '.join(desc_parts)
        lines.extend([
            'BEGIN:VEVENT',
            'UID:' + esc(uid),
            'DTSTAMP:' + stamp,
            'SUMMARY:' + esc(summary),
            'DESCRIPTION:' + esc(description),
        ])
        if time_text:
            dtstart, dtend = timed_dtstart(date, time_text)
            if dtstart is None:
                # Remove the half-written event rather than guessing a time.
                while lines[-1] != 'BEGIN:VEVENT':
                    lines.pop()
                lines.pop()
                continue
            lines.append('DTSTART:' + dtstart)
            lines.append('DTEND:' + dtend)
            trigger = '-PT1H'
        else:
            next_day = (datetime.date.fromisoformat(date) + datetime.timedelta(days=1)).strftime('%Y%m%d')
            lines.append('DTSTART;VALUE=DATE:' + date.replace('-', ''))
            lines.append('DTEND;VALUE=DATE:' + next_day)
            trigger = '-P2D'
        lines.extend([
            'BEGIN:VALARM', 'ACTION:DISPLAY', 'DESCRIPTION:Reminder',
            'TRIGGER:' + trigger, 'END:VALARM', 'END:VEVENT',
        ])
    lines.append('END:VCALENDAR')
    folded = []
    for line in lines:
        folded.extend(fold(line))
    return CRLF.join(folded) + CRLF


def demo_events():
    return [
        {'id': 'm_demo_1', 'type': 'deadline', 'date': '2026-02-20',
         'company': 'Example Bank', 'title': 'Graduate Finance Analyst',
         'link': 'https://careers.example.invalid/1', 'note': 'Apply by 2026-02-17'},
        {'id': 'app_2', 'type': 'next_step', 'date': '2026-02-12', 'time': '14:30',
         'company': 'Example Institute', 'title': 'Policy Assistant',
         'link': UNKNOWN, 'note': 'Online test, floating local time'},
    ]


def ro_connect(path):
    p = Path(path)
    if not p.exists():
        return None
    # Read-only URI as Alex requires for real databases.
    uri = 'file:' + str(p).replace(chr(92), '/') + '?mode=ro'
    try:
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error:
        return None


def table_columns(conn, table):
    try:
        return [r[1] for r in conn.execute('PRAGMA table_info(' + table + ')')]
    except sqlite3.Error:
        return []


def read_events_from_db(app_path, shortlist_path):
    events = []
    short = ro_connect(shortlist_path)
    if short:
        cols = table_columns(short, 'shortlist')
        if 'closing_date' in cols:
            for r in short.execute('SELECT * FROM shortlist'):
                row = dict(r)
                date = row.get('closing_date') or ''
                if not date or row.get('applied_on'):
                    continue
                events.append({
                    'id': row.get('merged_id') or UNKNOWN, 'type': 'deadline', 'date': date,
                    'company': row.get('company') or UNKNOWN, 'title': row.get('title') or UNKNOWN,
                    'link': row.get('apply_url') or UNKNOWN,
                    'note': row.get('readiness_summary') or '',
                })
        short.close()
    apps = ro_connect(app_path)
    if apps:
        cols = table_columns(apps, 'applications')
        if 'next_step_date' in cols:
            for r in apps.execute('SELECT * FROM applications'):
                row = dict(r)
                date = row.get('next_step_date') or ''
                if not date:
                    continue
                events.append({
                    'id': 'app_' + str(row.get('app_id') or UNKNOWN), 'type': 'next_step',
                    'date': date, 'company': row.get('company') or UNKNOWN,
                    'title': row.get('title') or UNKNOWN,
                    'link': row.get('apply_url') or UNKNOWN,
                    'note': row.get('next_step') or '',
                })
        apps.close()
    return events


def write_ics(path, text, overwrite=False):
    p = Path(path)
    if p.exists() and not overwrite:
        raise FileExistsError('Refusing to overwrite ' + str(p) + ' without --overwrite')
    with open(p, 'w', encoding='utf-8', newline='') as handle:
        handle.write(text)
    return p


def demo():
    text = build_ics(demo_events())
    path = write_ics(DEMO_OUT, text, overwrite=True)
    print('PIECE 4.9 | CHAPTER 4 | Make a calendar file from deadlines and next steps')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print('Wrote fake calendar:', path.name, '| events:', len(demo_events()))
    print('First lines:')
    for line in text.split(CRLF)[:12]:
        print(line)
    print('All lines are 75 octets or fewer:', all(len(line.encode('utf-8')) <= 75 for line in text.split(CRLF) if line))


def selftest():
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    raw = 'a,b;c' + BS + 'd' + LF + 'line'
    expected = 'a' + BS + ',b' + BS + ';c' + BS + BS + 'd' + BS + 'nline'
    check(esc(raw) == expected, 'escaping backslash, comma, semicolon and newline')
    check(BS + ',' in esc('a,b'), 'comma escaped')
    check(BS + ';' in esc('a;b'), 'semicolon escaped')
    check(BS + BS in esc('a' + BS + 'b'), 'backslash escaped')
    check(BS + 'n' in esc('a' + LF + 'b'), 'newline escaped')
    long_line = 'DESCRIPTION:' + 'x' * 200
    parts = fold(long_line)
    check(len(parts) > 1, 'long line folded')
    check(all(len(p.encode('utf-8')) <= 75 for p in parts), 'folded lines within 75 octets')
    check(all(p.startswith(' ') for p in parts[1:]), 'continuation lines start with space')
    event = {'id': 'm1', 'type': 'deadline', 'date': '2026-02-20',
             'company': 'Example Bank', 'title': 'Graduate Analyst',
             'link': 'https://careers.example.invalid/1', 'note': 'note; with, punctuation'}
    text1 = build_ics([event])
    text2 = build_ics([event])
    uid1 = [l for l in text1.split(CRLF) if l.startswith('UID:')][0]
    uid2 = [l for l in text2.split(CRLF) if l.startswith('UID:')][0]
    check(uid1 == uid2, 'UID stable across rebuilds')
    check('m1-deadline@jobfinder.invalid' in uid1, 'UID uses id and type')
    check('BEGIN:VCALENDAR' in text1 and 'END:VCALENDAR' in text1, 'calendar wrapper')
    check('VERSION:2.0' in text1 and 'CALSCALE:GREGORIAN' in text1, 'version and calscale')
    check('PRODID:' in text1, 'prodid present')
    check('DTSTAMP:' in text1, 'dtstamp present')
    check('DTSTART;VALUE=DATE:20260220' in text1, 'all-day deadline')
    check('TRIGGER:-P2D' in text1, 'two-day deadline alarm')
    timed = dict(event)
    timed['type'] = 'next_step'
    timed['date'] = '2026-02-12'
    timed['time'] = '14:30'
    text3 = build_ics([timed])
    check('DTSTART:20260212T143000' in text3, 'timed event floating local time')
    check('TRIGGER:-PT1H' in text3, 'one-hour timed alarm')
    check('DTSTART;VALUE=DATE' not in text3, 'timed event is not all-day')
    check('floating local time' in text3, 'floating time noted')
    empty = build_ics([])
    check('BEGIN:VCALENDAR' in empty and 'END:VCALENDAR' in empty, 'empty calendar valid')
    check('BEGIN:VEVENT' not in empty, 'empty calendar has no events')
    check(text1.endswith(CRLF), 'calendar ends with CRLF')
    check(all(len(line.encode('utf-8')) <= 75 for line in text1.split(CRLF) if line), 'all calendar lines folded')
    test_out = BASE / 'deadlines_selftest.ics'
    if test_out.exists():
        test_out.unlink()
    write_ics(test_out, text1)
    check(test_out.exists(), 'ics file written')
    try:
        write_ics(test_out, text1)
        check(False, 'second write should be refused')
    except FileExistsError:
        check(True, 'existing file not overwritten without --overwrite')
    write_ics(test_out, text1, overwrite=True)
    check(test_out.read_text(encoding='utf-8').startswith('BEGIN:VCALENDAR'), 'overwrite works when requested')
    test_out.unlink(missing_ok=True)
    print('SELFTEST PASSED (' + str(checks) + ' checks)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.9 stand-alone calendar builder')
    ap.add_argument('--demo', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--overwrite', action='store_true')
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
        events = read_events_from_db(APP_DB, SHORTLIST_DB)
        if not events:
            print('No real dated rows found in applications.sqlite / shortlist.sqlite.')
            print('Using fake demo events instead. No date was invented for rolling deadlines.')
            events = demo_events()
        text = build_ics(events)
        try:
            path = write_ics(OUT, text, args.overwrite)
        except FileExistsError as exc:
            print(str(exc))
            return
        print('Wrote', path.name, '| events:', len(events))
        print('Re-run with --overwrite to replace an existing file.')


if __name__ == '__main__':
    main()

# Assumptions:
# - Events with no date are skipped; no rolling-deadline date is invented.
# - A timed event is one hour long and uses floating local time, noted in DESCRIPTION.
# - Real databases are opened with a read-only SQLite URI.
