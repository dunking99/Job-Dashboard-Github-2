\"\"\"
=====================================================================
PIECE 4.5  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Check I am ready to apply to a job
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python readiness_check.py --demo     |     python readiness_check.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Pure function only. No browser, no network, no submit, no other piece.
# It reads plain dictionaries, so it works on its own fake data.

import argparse
import datetime
from pathlib import Path
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent
UNKNOWN = '_unknown_'
AGGREGATORS = ['adzuna', 'reed', 'jooble', 'totaljobs', 'prospects']


def to_date(value):
    # Unknown dates are empty strings. No date is invented.
    if not value or value == UNKNOWN:
        return None
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        return None


def source_list(value):
    # merged_sources may arrive as strings or small dictionaries.
    out = []
    for item in value or []:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict) and item.get('source'):
            out.append(str(item.get('source')))
    return out


def check_ready(job, shortlist_row, documents, answers, today):
    # Returns items, ready and a one-line summary.
    # The brief said list[dict] plus a summary; a dict keeps them together.
    today = to_date(today) or datetime.date.today()
    items = []
    def add(item, status, detail):
        items.append({'item': item, 'status': status, 'detail': detail})

    deadline = job.get('closing_date', '')
    d = to_date(deadline)
    if d is None:
        add('Application deadline', 'warn', 'could not tell: deadline is unknown or rolling')
    elif d < today:
        add('Application deadline', 'block', 'deadline passed on ' + d.isoformat())
    elif (d - today).days <= 2:
        add('Application deadline', 'warn', 'deadline is in ' + str((d - today).days) + ' days')
    else:
        add('Application deadline', 'ok', 'deadline is ' + d.isoformat())

    status = job.get('status', UNKNOWN)
    if status == 'closed':
        add('Job status', 'block', 'job is marked closed')
    elif status in ('', UNKNOWN):
        add('Job status', 'warn', 'could not tell: job status is unknown')
    else:
        add('Job status', 'ok', 'status is ' + str(status))

    cv = documents.get('cv', '')
    cv_approved = documents.get('cv_approved', False)
    cv_stale = documents.get('cv_stale', False)
    if not cv_approved or not cv:
        add('Approved CV', 'block', 'no approved CV for this job')
    elif cv_stale:
        add('Approved CV', 'warn', 'approved CV is marked stale')
    else:
        add('Approved CV', 'ok', 'approved CV exists and is not stale')

    if job.get('asks_cover_letter', False):
        letter = documents.get('letter', '')
        if not documents.get('letter_approved', False) or not letter:
            add('Approved cover letter', 'warn', 'job asks for a cover letter; none approved')
        else:
            add('Approved cover letter', 'ok', 'approved cover letter exists')
    else:
        add('Approved cover letter', 'ok', 'job does not ask for one')

    unanswered = []
    for q in answers.get('answer_yourself', []) or []:
        if isinstance(q, dict):
            text = q.get('question', UNKNOWN)
            answer = q.get('answer', '')
        else:
            text, answer = str(q), ''
        if not answer or answer == UNKNOWN:
            unanswered.append(text)
    if unanswered:
        add('Application questions', 'warn', 'unanswered: ' + '; '.join(unanswered))
    else:
        add('Application questions', 'ok', 'no unanswered answer_yourself questions')

    if job.get('full_description', 0) == 1:
        add('Full job description', 'ok', 'full description is present')
    elif job.get('description', UNKNOWN) in ('', UNKNOWN):
        add('Full job description', 'warn', 'could not tell: description is unknown')
    else:
        add('Full job description', 'warn', 'only a snippet is present; tailoring would not have been possible')

    apply_url = job.get('apply_url', '')
    if not apply_url or apply_url == UNKNOWN:
        add('Apply link', 'warn', 'could not tell: apply link is unknown')
    else:
        host = (urlparse(apply_url).hostname or '').lower()
        if any(name in host for name in AGGREGATORS):
            add('Apply link', 'warn', 'aggregator redirect: ' + host)
        else:
            add('Apply link', 'ok', 'direct link: ' + host)

    existing = shortlist_row.get('existing_applications', []) or []
    merged_id = job.get('merged_id', '')
    own = [r for r in existing if r.get('merged_id') == merged_id and r.get('applied_on')]
    if own:
        add('Already applied', 'block', 'already applied to this job on ' + str(own[0].get('applied_on')))
    else:
        sources = source_list(job.get('merged_sources', []))
        duplicates = [r for r in existing if r.get('source') in sources and r.get('applied_on')]
        if duplicates:
            add('Already applied', 'warn', 'applied to a duplicate through another source: ' + str(duplicates[0].get('source')))
        else:
            add('Already applied', 'ok', 'no matching application found')

    rtw = answers.get('right_to_work_uk', UNKNOWN)
    if not rtw or rtw == UNKNOWN:
        add('Right to work answer', 'warn', 'profile is empty: you will be asked')
    else:
        add('Right to work answer', 'ok', 'profile has an answer')

    if cv and not Path(cv).exists():
        add('CV file on disk', 'block', 'CV file does not exist: ' + str(cv))
    elif cv:
        add('CV file on disk', 'ok', 'CV file exists')
    else:
        add('CV file on disk', 'block', 'could not tell: no CV path')

    if job.get('asks_cover_letter', False):
        letter = documents.get('letter', '')
        if letter and not Path(letter).exists():
            add('Cover letter file on disk', 'warn', 'cover letter file does not exist: ' + str(letter))
        elif letter:
            add('Cover letter file on disk', 'ok', 'cover letter file exists')
        else:
            add('Cover letter file on disk', 'warn', 'could not tell: no cover letter path')
    else:
        add('Cover letter file on disk', 'ok', 'not needed for this job')

    blocks = sum(1 for x in items if x['status'] == 'block')
    warns = sum(1 for x in items if x['status'] == 'warn')
    ready = blocks == 0
    if ready:
        summary = 'Ready: no blocking checks; ' + str(warns) + ' warnings.'
    else:
        summary = 'Not ready: ' + str(blocks) + ' blocking checks and ' + str(warns) + ' warnings.'
    return {'items': items, 'ready': ready, 'summary': summary}


def make_fake_files(folder):
    folder.mkdir(exist_ok=True)
    cv = folder / 'cv_demo.txt'
    letter = folder / 'letter_demo.txt'
    cv.write_text('Fake CV for Alex Example. No real personal data.', encoding='utf-8')
    letter.write_text('Fake cover letter for Alex Example.', encoding='utf-8')
    return cv, letter


def demo():
    folder = BASE / 'readiness_demo_files'
    cv, letter = make_fake_files(folder)
    job = {
        'merged_id': 'm_demo_001', 'title': 'Graduate Policy Analyst',
        'company': 'Example Employer', 'closing_date': '2026-02-12',
        'status': 'open', 'full_description': 0,
        'apply_url': 'https://careers.example.invalid/apply/1',
        'description': 'Short snippet only.', 'asks_cover_letter': True,
        'merged_sources': [{'source': 'reed'}, {'source': 'ats'}],
    }
    shortlist_row = {'existing_applications': [{'merged_id': 'm_other', 'source': 'reed', 'applied_on': '2026-01-20'}]}
    documents = {'cv': str(cv), 'letter': str(letter), 'cv_approved': True,
                 'cv_stale': False, 'letter_approved': True}
    answers = {'right_to_work_uk': UNKNOWN,
               'answer_yourself': [{'question': 'Why this team?', 'answer': ''}]}
    result = check_ready(job, shortlist_row, documents, answers, '2026-02-10')
    print('PIECE 4.5 | CHAPTER 4 | Check I am ready to apply to a job')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print('Fake files created in:', folder.name)
    for item in result['items']:
        print(item['status'].upper(), '|', item['item'], '|', item['detail'])
    print('ready:', result['ready'])
    print(result['summary'])


def base_job():
    return {
        'merged_id': 'm_test', 'title': 'Graduate Analyst', 'company': 'Example Employer',
        'closing_date': '2026-03-01', 'status': 'open', 'full_description': 1,
        'apply_url': 'https://careers.example.invalid/apply', 'description': 'Full text',
        'asks_cover_letter': False, 'merged_sources': [],
    }


def base_docs(cv, letter):
    return {'cv': str(cv), 'letter': str(letter), 'cv_approved': True,
            'cv_stale': False, 'letter_approved': True}


def selftest():
    folder = BASE / 'readiness_selftest_files'
    cv, letter = make_fake_files(folder)
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    today = '2026-02-10'
    good = check_ready(base_job(), {}, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(good['ready'] is True, 'clean job is ready')
    check('Ready:' in good['summary'], 'ready summary')
    job = base_job(); job['closing_date'] = '2026-02-09'
    r = check_ready(job, {}, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(any(x['status'] == 'block' and x['item'] == 'Application deadline' for x in r['items']), 'past deadline blocks')
    job = base_job(); job['closing_date'] = '2026-02-10'
    r = check_ready(job, {}, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(any(x['status'] == 'warn' and 'deadline is in 0 days' in x['detail'] for x in r['items']), 'today deadline warns')
    job = base_job(); job['closing_date'] = '2026-02-12'
    r = check_ready(job, {}, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(any(x['status'] == 'warn' and 'deadline is in 2 days' in x['detail'] for x in r['items']), 'two-day boundary warns')
    job = base_job(); job['closing_date'] = '2026-02-13'
    r = check_ready(job, {}, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(not any(x['item'] == 'Application deadline' and x['status'] != 'ok' for x in r['items']), 'three-day deadline ok')
    job = base_job(); job['closing_date'] = ''
    r = check_ready(job, {}, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(any('could not tell' in x['detail'] for x in r['items']), 'unknown deadline says could not tell')
    job = base_job(); job['status'] = 'closed'
    r = check_ready(job, {}, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(any(x['status'] == 'block' and x['item'] == 'Job status' for x in r['items']), 'closed blocks')
    docs = base_docs(cv, letter); docs['cv_approved'] = False
    r = check_ready(base_job(), {}, docs, {'right_to_work_uk': 'Yes'}, today)
    check(any(x['status'] == 'block' and x['item'] == 'Approved CV' for x in r['items']), 'no approved CV blocks')
    docs = base_docs(cv, letter); docs['cv_stale'] = True
    r = check_ready(base_job(), {}, docs, {'right_to_work_uk': 'Yes'}, today)
    check(any(x['status'] == 'warn' and 'stale' in x['detail'] for x in r['items']), 'stale CV warns')
    job = base_job(); job['asks_cover_letter'] = True
    docs = base_docs(cv, letter); docs['letter_approved'] = False
    r = check_ready(job, {}, docs, {'right_to_work_uk': 'Yes'}, today)
    check(any(x['status'] == 'warn' and x['item'] == 'Approved cover letter' for x in r['items']), 'missing letter warns')
    answers = {'right_to_work_uk': 'Yes', 'answer_yourself': [{'question': 'Why?', 'answer': ''}]}
    r = check_ready(base_job(), {}, base_docs(cv, letter), answers, today)
    check(any('unanswered' in x['detail'] for x in r['items']), 'unanswered question warns')
    job = base_job(); job['full_description'] = 0
    r = check_ready(job, {}, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(any('snippet' in x['detail'] for x in r['items']), 'snippet description warns')
    job = base_job(); job['apply_url'] = 'https://adzuna.example/redirect/1'
    r = check_ready(job, {}, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(any('aggregator redirect' in x['detail'] for x in r['items']), 'aggregator redirect warns')
    shortlist = {'existing_applications': [{'merged_id': 'm_test', 'applied_on': '2026-01-01'}]}
    r = check_ready(base_job(), shortlist, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(any(x['status'] == 'block' and x['item'] == 'Already applied' for x in r['items']), 'already applied blocks')
    job = base_job(); job['merged_sources'] = [{'source': 'reed'}]
    shortlist = {'existing_applications': [{'merged_id': 'x', 'source': 'reed', 'applied_on': '2026-01-01'}]}
    r = check_ready(job, shortlist, base_docs(cv, letter), {'right_to_work_uk': 'Yes'}, today)
    check(any('duplicate through another source' in x['detail'] for x in r['items']), 'duplicate source warns')
    r = check_ready(base_job(), {}, base_docs(cv, letter), {'right_to_work_uk': UNKNOWN}, today)
    check(any('you will be asked' in x['detail'] for x in r['items']), 'missing right to work warns')
    docs = base_docs(cv, letter); docs['cv'] = str(folder / 'missing_cv.txt')
    r = check_ready(base_job(), {}, docs, {'right_to_work_uk': 'Yes'}, today)
    check(any(x['status'] == 'block' and 'CV file does not exist' in x['detail'] for x in r['items']), 'missing CV file blocks')
    check(isinstance(r['items'], list), 'items is a list of dicts')
    check(all(set(x.keys()) == {'item', 'status', 'detail'} for x in r['items']), 'item shape')
    print('SELFTEST PASSED (' + str(checks) + ' checks)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.5 stand-alone readiness check')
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
        print('Try: python readiness_check.py --demo')
        print('Or:  python readiness_check.py --selftest')


if __name__ == '__main__':
    main()

# Assumptions:
# - check_ready returns {'items', 'ready', 'summary'} rather than a bare list.
# - Duplicate detection uses merged_id plus the supplied merged_sources list.
# - right_to_work_uk is passed inside answers because the signature has no profile argument.
