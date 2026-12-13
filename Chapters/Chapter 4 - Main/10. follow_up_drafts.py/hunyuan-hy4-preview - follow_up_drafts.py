\"\"\"
=====================================================================
PIECE 4.10  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Draft chase and thank-you messages (never sent)
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python follow_up_drafts.py --demo     |     python follow_up_drafts.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Templates only. No SMTP, no API, no messaging code, no clipboard automation.
# No live services, no secrets, no real personal data, no invented names.

import argparse
import datetime
from pathlib import Path

UNKNOWN = '_unknown_'
# Illustrative fixed UK bank holiday list. Alex can edit this list.
BANK_HOLIDAYS = [
    '2026-01-01', '2026-04-03', '2026-04-06', '2026-05-04',
    '2026-05-25', '2026-08-31', '2026-12-25', '2026-12-28',
]
KINDS = ['chase_application', 'thank_you_interview', 'chase_after_interview',
         'accept_offer', 'decline_offer', 'withdraw', 'ask_for_feedback',
         'request_adjustment']
LABEL = 'DRAFT: never sent automatically'

TEMPLATES = {
    'chase_application': '''Dear {recruiter},

I applied for the {role} role at {company} on {applied}. I am writing to ask whether there is an update on my application.

Kind regards,
{name}''',
    'thank_you_interview': '''Dear {interviewer},

Thank you for interviewing me for the {role} role at {company} on {interview}. I appreciated the conversation.

Kind regards,
{name}''',
    'chase_after_interview': '''Dear {recruiter},

I interviewed for the {role} role at {company} on {interview}. I am writing to ask whether there is an update.

Kind regards,
{name}''',
    'accept_offer': '''Dear {recruiter},

Thank you for the offer for the {role} role at {company}. I am pleased to accept.

Kind regards,
{name}''',
    'decline_offer': '''Dear {recruiter},

Thank you for the offer for the {role} role at {company}. I am writing to decline the offer.

Kind regards,
{name}''',
    'withdraw': '''Dear {recruiter},

I am writing to withdraw my application for the {role} role at {company}, applied for on {applied}.

Kind regards,
{name}''',
    'ask_for_feedback': '''Dear {recruiter},

Thank you for updating me on my application for the {role} role at {company}. I would be grateful for any feedback you are able to share.

Kind regards,
{name}''',
    'request_adjustment': '''Dear {recruiter},

I would like to request an adjustment for the [stage] of my application for the {role} role at {company}. The adjustment I need is [what I need]. Please let me know the best way to arrange this.

Kind regards,
{name}''',
}
SUBJECTS = {
    'chase_application': 'Application update: {role} at {company}',
    'thank_you_interview': 'Thank you: {role} at {company}',
    'chase_after_interview': 'Interview update: {role} at {company}',
    'accept_offer': 'Offer acceptance: {role} at {company}',
    'decline_offer': 'Offer decline: {role} at {company}',
    'withdraw': 'Withdrawal: {role} at {company}',
    'ask_for_feedback': 'Feedback request: {role} at {company}',
    'request_adjustment': 'Adjustment request: {role} at {company}',
}


def to_date(value):
    if not value or value == UNKNOWN:
        return None
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        return None


def working_days_between(start, end):
    # Monday to Friday, excluding BANK_HOLIDAYS. Start date is not counted.
    s, e = to_date(start), to_date(end)
    if s is None or e is None or e < s:
        return None
    count = 0
    day = s + datetime.timedelta(days=1)
    while day <= e:
        if day.weekday() < 5 and day.isoformat() not in BANK_HOLIDAYS:
            count += 1
        day += datetime.timedelta(days=1)
    return count


def value_or(value, placeholder):
    if not value or value == UNKNOWN:
        return placeholder
    return str(value)


def placeholders_in(text):
    out = []
    start = -1
    for i, ch in enumerate(str(text)):
        if ch == '[':
            start = i + 1
        elif ch == ']' and start >= 0:
            out.append('[' + text[start:i] + ']')
            start = -1
    return out


def capitalised_words(text):
    words = set()
    for raw in str(text).split():
        word = raw.strip('.,;:!?()[]')
        if word and word[0].isupper() and word.isalpha():
            words.add(word)
    return words


def draft_message(kind, application, personal, today, generate=None):
    if kind not in KINDS:
        raise ValueError('Unknown draft kind: ' + str(kind))
    app = application or {}
    me = personal or {}
    company = value_or(app.get('company'), '[company]')
    role = value_or(app.get('title'), '[role]')
    applied = value_or(app.get('applied_on'), '[date applied]')
    interview = value_or(app.get('interview_date'), '[interview date]')
    recruiter = value_or(me.get('recruiter_name') or app.get('recruiter_name'), '[recruiter name]')
    interviewer = value_or(me.get('interviewer_name') or app.get('interviewer_name'), '[interviewer name]')
    name = value_or(me.get('name'), '[my name]')
    values = {'company': company, 'role': role, 'applied': applied,
              'interview': interview, 'recruiter': recruiter,
              'interviewer': interviewer, 'name': name}
    subject = SUBJECTS[kind].format(**values)
    body = TEMPLATES[kind].format(**values)
    # Protect only facts that this particular template actually mentions.
    facts = []
    for candidate in [app.get('company'), app.get('title'), app.get('applied_on'),
                      app.get('interview_date'), app.get('status'), me.get('name')]:
        if candidate and candidate != UNKNOWN and str(candidate) in body:
            facts.append(str(candidate))
    timing_note = ('Working days are Monday to Friday, excluding the fixed UK bank holiday list '
                   'at the top of this file; the application date is not counted. '
                   'Thank-you rule: within 2 calendar days of the interview date.')
    eligible = True
    reason = 'No timing rule for this kind.'
    if kind == 'chase_application':
        days = working_days_between(app.get('applied_on'), today)
        if days is None:
            eligible = False
            reason = 'could not tell: applied_on is unknown'
        elif days < 10:
            eligible = False
            reason = 'Too early to chase: ' + str(days) + ' working days since applied_on'
        else:
            reason = 'Chase offered after ' + str(days) + ' working days'
    elif kind == 'thank_you_interview':
        interview_date, today_date = to_date(app.get('interview_date')), to_date(today)
        if interview_date is None or today_date is None:
            eligible = False
            reason = 'could not tell: interview date is unknown'
        else:
            delta = (today_date - interview_date).days
            if delta < 0 or delta > 2:
                eligible = False
                reason = 'Thank-you only within 2 days of the interview date'
            else:
                reason = 'Thank-you offered ' + str(delta) + ' days after the interview'
    if not eligible:
        body = 'No draft offered. ' + reason
    elif generate:
        proposed = generate(body)
        if not isinstance(proposed, str):
            raise ValueError('Rewording must return text')
        if any(fact not in proposed for fact in facts):
            raise ValueError('Rewording removed facts')
        if capitalised_words(proposed) - capitalised_words(body):
            raise ValueError('Rewording added a possible name or fact')
        if set(placeholders_in(proposed)) - set(placeholders_in(body)):
            raise ValueError('Rewording added a new placeholder')
        body = proposed
        reason = reason + '; template lightly reworded, no facts added'
    return {
        'label': LABEL, 'kind': kind, 'eligible': eligible, 'reason': reason,
        'timing_note': timing_note, 'subject': subject, 'body': body,
        'placeholders': placeholders_in(body), 'facts_used': facts,
    }


def demo():
    application = {
        'company': 'Example Bank', 'title': 'Graduate Finance Analyst',
        'applied_on': '2026-01-05', 'interview_date': '2026-02-10',
        'status': 'interview', 'recruiter_name': UNKNOWN, 'interviewer_name': UNKNOWN,
    }
    personal = {'name': 'Alex Example', 'recruiter_name': UNKNOWN, 'interviewer_name': UNKNOWN}
    today = '2026-02-12'
    print('PIECE 4.10 | CHAPTER 4 | Draft chase and thank-you messages (never sent)')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print('Fake application only. No message is sent.')
    for kind in KINDS:
        draft = draft_message(kind, application, personal, today)
        print(kind, '| eligible:', draft['eligible'], '|', draft['reason'])
        print('  subject:', draft['subject'])
        print('  placeholders:', draft['placeholders'])
    print(draft_message('thank_you_interview', application, personal, today)['body'])


def selftest():
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    check(working_days_between('2026-01-02', '2026-01-05') == 1, 'weekend excluded')
    check(working_days_between('2025-12-31', '2026-01-02') == 1, 'bank holiday excluded')
    check(working_days_between('2026-01-05', '2026-01-16') == 9, 'ninth working day boundary')
    check(working_days_between('2026-01-05', '2026-01-19') == 10, 'tenth working day boundary')
    app = {'company': 'Example Bank', 'title': 'Graduate Analyst',
           'applied_on': '2026-01-05', 'interview_date': '2026-02-10',
           'status': 'applied'}
    personal = {'name': 'Alex Example'}
    early = draft_message('chase_application', app, personal, '2026-01-16')
    check(early['eligible'] is False, 'chase before 10 working days not offered')
    check('Too early' in early['reason'], 'early chase reason')
    ok = draft_message('chase_application', app, personal, '2026-01-19')
    check(ok['eligible'] is True, 'chase at 10 working days offered')
    check('Example Bank' in ok['body'], 'company fact kept')
    unknown_app = dict(app)
    unknown_app['applied_on'] = ''
    check(draft_message('chase_application', unknown_app, personal, '2026-02-01')['eligible'] is False, 'unknown applied date not offered')
    check(draft_message('thank_you_interview', app, personal, '2026-02-12')['eligible'] is True, 'thank-you at 2 days offered')
    check(draft_message('thank_you_interview', app, personal, '2026-02-13')['eligible'] is False, 'thank-you at 3 days not offered')
    check(draft_message('thank_you_interview', app, personal, '2026-02-09')['eligible'] is False, 'thank-you before interview not offered')
    draft = draft_message('thank_you_interview', app, personal, '2026-02-12')
    check('[interviewer name]' in draft['placeholders'], 'unknown interviewer placeholder')
    check('Dr Smith' not in draft['body'], 'no invented interviewer name')
    check(draft['label'] == LABEL, 'draft label present')
    check(all('label' in draft_message(k, app, personal, '2026-02-12') for k in KINDS), 'all eight kinds produce a draft')
    check('[my name]' in draft_message('withdraw', app, {}, '2026-02-12')['placeholders'], 'unknown name placeholder')
    adjust = draft_message('request_adjustment', app, personal, '2026-02-12')
    check('[what I need]' in adjust['body'], 'adjustment placeholder present')
    check(all(word not in adjust['body'].lower() for word in ['health', 'disability', 'condition']), 'adjustment states no health information')
    def reword(text):
        return text.replace('I am writing to withdraw', 'I withdraw')
    reworded = draft_message('withdraw', app, personal, '2026-02-12', generate=reword)
    check('I withdraw' in reworded['body'], 'light reword accepted')
    def add_fact(text):
        return text + ' Dr Smith will call.'
    try:
        draft_message('withdraw', app, personal, '2026-02-12', generate=add_fact)
        check(False, 'generator adding a name should fail')
    except ValueError:
        check(True, 'generator cannot add a name')
    source = Path(__file__).read_text(encoding='utf-8')
    smtp_word = 'smtp' + 'lib'
    api_word = 'request' + 's'
    clipboard_word = 'clip' + 'board'
    check(smtp_word not in source, 'no SMTP library in file')
    check(api_word not in source, 'no HTTP client library in file')
    check(clipboard_word not in source, 'no clipboard automation in file')
    check('Working days are Monday to Friday' in draft['timing_note'], 'working-day rule stated')
    check(isinstance(draft['facts_used'], list), 'facts used listed')
    print('SELFTEST PASSED (' + str(checks) + ' checks)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.10 stand-alone draft writer, never sends')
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
        print('Try: python follow_up_drafts.py --demo')
        print('Or:  python follow_up_drafts.py --selftest')


if __name__ == '__main__':
    main()

# Assumptions:
# - The bank holiday list is illustrative and fixed at the top of this file.
# - generate is an optional callable that may only reword; new names, facts or placeholders are rejected.
# - No recipient address is stored: a draft is text only, never a message.
