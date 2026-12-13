\"\"\"
=====================================================================
PIECE 4.4  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Open one form in a visible browser, fill it, stop before Submit
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python prefill_runner.py --demo     |     python prefill_runner.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Only this Chapter 4 piece drives a browser.
# Extra library:
#   pip install playwright
#   playwright install chromium
# It does not import any other piece. The scanning and mapping helpers
# below are deliberate small COPIES of 4.2 and 4.3, noted in comments.
# It NEVER clicks Submit, Apply, Send, Finish, Confirm, Complete or Next.
# It NEVER solves or evades a CAPTCHA. It NEVER touches passwords or OTPs.
# It NEVER submits an application. No screenshots are saved.

import argparse
import functools
import http.server
import importlib.util
import json
import re
import socketserver
import threading
import time
import datetime
from pathlib import Path
from urllib.parse import urlparse

try:
    from bs4 import BeautifulSoup
except ImportError:
    raise SystemExit('This piece needs beautifulsoup4. Install: pip install beautifulsoup4')

BASE = Path(__file__).resolve().parent
REPORT_DIR = BASE / 'prefill_reports'
BLOCK_FILE = BASE / 'do_not_automate.txt'
DEMO_DIR = BASE / 'demo_forms_prefill'
UNKNOWN = '_unknown_'
REMINDER = 'Some websites forbid automation in their terms. You are responsible for using this on pages where it is allowed. Nothing will be submitted.'

# ------------------------- pure helpers -------------------------

def norm_copy(text):
    return ' '.join(''.join(ch if ch.isalnum() else ' ' for ch in str(text or '').lower()).split())


def is_submit_like(text):
    # Pure button-text blocklist. Deliberately broad: if unsure, do not click.
    t = norm_copy(text)
    if not t:
        return False
    safe_words = ['attach cv', 'add another', 'upload', 'choose file', 'preview', 'back', 'download', 'save draft']
    strong_words = ['submit', 'apply', 'send', 'finish', 'confirm', 'complete', 'next', 'continue', 'final', 'review and submit']
    if any(w in t for w in safe_words) and not any(w in t for w in strong_words):
        return False
    return any(w in t for w in strong_words)


def ensure_block_file():
    if not BLOCK_FILE.exists():
        BLOCK_FILE.write_text('', encoding='utf-8')
    return BLOCK_FILE


def host_blocked(url, path=None):
    path = Path(path) if path else ensure_block_file()
    if not path.exists():
        return False
    host = (urlparse(url).hostname or '').lower()
    lines = [line.strip().lower() for line in path.read_text(encoding='utf-8').splitlines()]
    return host in [line for line in lines if line and not line.startswith('#')]


def write_report(job_id, url, hint, plan, counts, blockers=None):
    # Report holds keys and reasons only. It never saves personal values.
    REPORT_DIR.mkdir(exist_ok=True)
    safe_id = re.sub(r'[^A-Za-z0-9_-]+', '_', job_id)
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    path = REPORT_DIR / (safe_id + '_' + stamp + '.json')
    actions = []
    for p in plan:
        f = p.get('field', {}) if isinstance(p, dict) else {}
        actions.append({
            'label': f.get('label', UNKNOWN),
            'profile_key': p.get('profile_key') or UNKNOWN,
            'action': p.get('action', 'ask'),
            'reason': p.get('reason', ''),
            'required': bool(f.get('required', False)),
        })
    report = {
        'url': url, 'platform_hint': hint, 'actions': actions,
        'counts': counts, 'blockers': blockers or [],
        'state': 'NOT SUBMITTED', 'values_saved': False,
    }
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    return path


# ------------- small COPY of scanning logic from piece 4.2 -------------

def hidden_by_style_copy(tag):
    for node in [tag] + list(tag.parents)[:3]:
        style = (node.get('style') or '').lower().replace(' ', '')
        if 'display:none' in style or 'visibility:hidden' in style:
            return True
        if 'position:absolute' in style and ('left:-' in style or 'top:-' in style):
            return True
    return False


def is_honeypot_copy(tag):
    name = (tag.get('name') or tag.get('id') or '').lower()
    if any(x in name for x in ['honeypot', 'bot_field', 'website_url2']):
        return True
    if (tag.get('aria-hidden') or '').lower() == 'true':
        return True
    return hidden_by_style_copy(tag)


def label_copy(tag, soup):
    if tag.get('id'):
        node = soup.find('label', attrs={'for': tag.get('id')})
        if node and node.get_text(' ', strip=True):
            return ' '.join(node.get_text(' ', strip=True).split())[:120]
    wrapping = tag.find_parent('label')
    if wrapping and wrapping.get_text(' ', strip=True):
        return ' '.join(wrapping.get_text(' ', strip=True).split())[:120]
    if tag.get('aria-label'):
        return str(tag.get('aria-label'))[:120]
    if tag.get('placeholder'):
        return str(tag.get('placeholder'))[:120]
    container = tag.find_parent(['div', 'section', 'form', 'fieldset']) or tag.parent
    for node in tag.find_all_previous(['p', 'span', 'h1', 'h2', 'h3', 'legend', 'label']):
        if container == node.parent or container in list(node.parents):
            text = ' '.join(node.get_text(' ', strip=True).split())
            if text:
                return text[:120]
    return UNKNOWN


def selector_copy(tag):
    if tag.get('id'):
        return '#' + tag.get('id')
    if tag.get('name'):
        return '[name=' + chr(39) + tag.get('name') + chr(39) + ']'
    if tag.get('placeholder'):
        return '[placeholder=' + chr(39) + tag.get('placeholder') + chr(39) + ']'
    return ''


def scan_form_copy(html):
    soup = BeautifulSoup(html, 'html.parser')
    low = html.lower()
    text = ' '.join(soup.get_text(' ', strip=True).split()).lower()
    blockers = []
    if any(m in low for m in ['g-recaptcha', 'h-captcha', 'cf-turnstile', 'captcha']):
        blockers.append('CAPTCHA or challenge element found. A human must handle it.')
    if soup.find('input', attrs={'type': 'password'}) and any(w in text for w in ['log in', 'login', 'sign in']):
        blockers.append('Login form found. Alex must log in himself in the open window.')
    if any(w in text for w in ['verification page', 'verify your email', 'one-time code', 'access denied', 'verification code']):
        blockers.append('Verification or access-denied page found. A human must handle it.')
    if soup.find(attrs={'autocomplete': 'one-time-code'}):
        blockers.append('One-time-code field found. A human must handle it.')
    hint = 'unknown'
    if 'application_form' in low or 'greenhouse' in low:
        hint = 'greenhouse'
    elif 'lever-application' in low or ('application-form' in low and 'postings' in low):
        hint = 'lever'
    elif 'ashby' in low:
        hint = 'ashby'
    fields = []
    honeypots = 0
    ignored = 0
    groups = {}
    for pos, tag in enumerate(soup.find_all(['input', 'select', 'textarea'])):
        if is_honeypot_copy(tag):
            honeypots += 1
            continue
        raw = (tag.get('type') or '').lower()
        if raw == 'hidden' or tag.has_attr('hidden'):
            ignored += 1
            continue
        if raw in ('submit', 'button', 'reset', 'image'):
            ignored += 1
            continue
        signals = ' '.join([tag.get('name') or '', tag.get('id') or '', tag.get('autocomplete') or '']).lower()
        if any(x in signals for x in ['otp', 'one-time', '2fa', 'verification code']):
            typ = 'otp'
        elif raw == 'password':
            typ = 'password'
        elif tag.name == 'textarea':
            typ = 'textarea'
        elif tag.name == 'select':
            typ = 'select'
        elif raw in ('radio', 'checkbox', 'file', 'date', 'number', 'email', 'tel', 'text'):
            typ = raw
        else:
            typ = 'text'
        label = label_copy(tag, soup)
        options = []
        if tag.name == 'select':
            options = [' '.join(o.get_text(' ', strip=True).split()) for o in tag.find_all('option')]
        if typ in ('radio', 'checkbox'):
            key = (tag.get('name') or '', typ)
            option = label if label != UNKNOWN else (tag.get('value') or UNKNOWN)
            if key not in groups:
                descriptor = {
                    'id': tag.get('id') or '', 'name': tag.get('name') or '', 'type': typ,
                    'label': label, 'placeholder': tag.get('placeholder') or '',
                    'autocomplete': tag.get('autocomplete') or '', 'required': tag.has_attr('required'),
                    'options': [], 'group_label': label, 'selector': selector_copy(tag), 'position': pos,
                }
                groups[key] = descriptor
                fields.append(descriptor)
            if option not in groups[key]['options']:
                groups[key]['options'].append(option)
            continue
        fields.append({
            'id': tag.get('id') or '', 'name': tag.get('name') or '', 'type': typ,
            'label': label, 'placeholder': tag.get('placeholder') or '',
            'autocomplete': tag.get('autocomplete') or '', 'required': tag.has_attr('required') or (tag.get('aria-required') or '').lower() == 'true' or '*' in label,
            'options': options, 'group_label': '', 'selector': selector_copy(tag), 'position': pos,
        })
    return {'fields': fields, 'blockers': blockers, 'honeypots': honeypots,
            'ignored': ignored, 'platform_hint': hint}


# ------------- small COPY of mapping logic from piece 4.3 -------------

SYNONYMS_COPY = {
    'first_name': ['first name', 'given name', 'forename'],
    'last_name': ['last name', 'family name', 'surname'],
    'full_name': ['full name', 'your name', 'complete name'],
    'email': ['email', 'e mail', 'email address'],
    'phone': ['phone', 'mobile', 'telephone', 'contact number'],
    'town_city': ['town', 'city', 'town or city'],
    'postcode': ['postcode', 'post code'],
    'country': ['country'],
    'linkedin_url': ['linkedin', 'linkedin profile'],
    'cv_path': ['cv', 'resume', 'curriculum vitae', 'upload cv'],
    'cover_letter_path': ['cover letter', 'covering letter', 'upload cover letter'],
    'right_to_work_uk': ['right to work uk', 'right to work'],
    'graduation_month_year': ['graduation month year', 'graduation date'],
}
AUTOCOMPLETE_COPY = {'given-name': 'first_name', 'family-name': 'last_name',
                     'email': 'email', 'tel': 'phone', 'postal-code': 'postcode'}
SENSITIVE_COPY = ['right_to_work_uk', 'gender', 'ethnicity', 'nationality', 'salary_expectation']
CONSENT_COPY = ['privacy_policy_agreement', 'marketing_consent', 'terms_and_conditions', 'confirm_information_true']
CONSENT_WORDS_COPY = ['privacy', 'consent', 'terms', 'i agree', 'i confirm', 'i declare']
EQUIV_COPY = {'y': 'yes', 'yes': 'yes', 'true': 'yes', 'n': 'no', 'no': 'no',
              'false': 'no', 'uk': 'uk', 'united kingdom': 'uk', 'great britain': 'uk'}


def norm_option_copy(text):
    n = norm_copy(text)
    return EQUIV_COPY.get(n, n)


def option_matches_copy(value, options):
    target = norm_option_copy(value)
    return [o for o in options if norm_option_copy(o) == target]


def profile_get(profile, key):
    item = profile.get(key, {})
    if isinstance(item, dict):
        return (item.get('value', UNKNOWN), item.get('policy', 'ask'))
    return (UNKNOWN, 'ask')


def score_copy(field):
    label = norm_copy(field.get('label', ''))
    weak = norm_copy(' '.join([field.get('name', ''), field.get('id', ''),
                               field.get('autocomplete', ''), field.get('placeholder', '')]))
    auto = str(field.get('autocomplete') or '').lower().strip()
    if auto in AUTOCOMPLETE_COPY:
        return (AUTOCOMPLETE_COPY[auto], 0.95, 'strong autocomplete signal')
    best = []
    for key, phrases in SYNONYMS_COPY.items():
        for phrase in phrases:
            p = norm_copy(phrase)
            if label and label == p:
                best.append((key, 0.95, 'exact synonym match'))
            elif label and p in label:
                best.append((key, 0.85, 'synonym inside longer label'))
            elif p in weak:
                best.append((key, 0.7, 'weak signal only'))
    if not best:
        return (None, 0.0, 'no sure match')
    best.sort(key=lambda x: -x[1])
    if len(best) > 1 and best[0][1] == best[1][1] and best[0][0] != best[1][0]:
        return (None, 0.5, 'two keys equally plausible')
    key, confidence, reason = best[0]
    if key == 'phone' and any(w in label for w in ['employer', 'emergency', 'manager']):
        return (None, 0.5, 'could not tell safely')
    if key == 'full_name' and any(w in label for w in ['referral', 'referee', 'manager']):
        return (None, 0.5, 'could not tell safely')
    return (key, confidence, reason)


def has_first_and_last_copy(fields):
    first = any(norm_copy(f.get('label', '')) in ['first name', 'given name', 'forename'] for f in fields)
    last = any(norm_copy(f.get('label', '')) in ['last name', 'family name', 'surname'] for f in fields)
    return first and last


def map_fields_copy(fields, profile, min_confidence=0.85):
    plan = []
    suppress = has_first_and_last_copy(fields)
    for field in fields:
        typ = field.get('type', 'text')
        label = field.get('label', UNKNOWN)
        if typ in ('password', 'otp'):
            plan.append({'field': field, 'profile_key': None, 'value': '', 'confidence': 0.0,
                         'action': 'skip', 'reason': 'never filled: password or one-time code'})
            continue
        if typ in ('radio', 'checkbox') and any(w in str(label).lower() for w in CONSENT_WORDS_COPY):
            plan.append({'field': field, 'profile_key': None, 'value': '', 'confidence': 0.0,
                         'action': 'ask', 'reason': 'consent or declaration: Alex decides'})
            continue
        if typ == 'textarea' and (str(label).strip().endswith('?') or str(label).lower().startswith('why')):
            plan.append({'field': field, 'profile_key': None, 'value': '', 'confidence': 0.0,
                         'action': 'ask', 'reason': 'free text question: Alex writes the answer'})
            continue
        if typ == 'file':
            low = norm_copy(label)
            if any(x in low for x in ['cv', 'resume', 'curriculum vitae']):
                key = 'cv_path'
            elif 'cover letter' in low or 'covering letter' in low:
                key = 'cover_letter_path'
            else:
                plan.append({'field': field, 'profile_key': None, 'value': '', 'confidence': 0.0,
                             'action': 'ask', 'reason': 'file type not mapped: Alex chooses'})
                continue
            value, policy = profile_get(profile, key)
            action = 'fill' if value not in ('', UNKNOWN) and policy == 'auto' else 'ask'
            reason = 'file path stored and policy auto' if action == 'fill' else 'no usable file path or policy is not auto'
            plan.append({'field': field, 'profile_key': key, 'value': value, 'confidence': 0.95,
                         'action': action, 'reason': reason})
            continue
        key, confidence, reason = score_copy(field)
        if suppress and key == 'full_name':
            plan.append({'field': field, 'profile_key': key, 'value': '', 'confidence': confidence,
                         'action': 'skip', 'reason': 'form has both first and last name; never use full_name'})
            continue
        if key in CONSENT_COPY:
            plan.append({'field': field, 'profile_key': key, 'value': '', 'confidence': confidence,
                         'action': 'ask', 'reason': 'consent key: never automatic'})
            continue
        value, policy = profile_get(profile, key)
        if key is None or confidence < min_confidence:
            plan.append({'field': field, 'profile_key': key, 'value': '', 'confidence': confidence,
                         'action': 'ask', 'reason': reason})
            continue
        if key in SENSITIVE_COPY and policy != 'auto':
            plan.append({'field': field, 'profile_key': key, 'value': '', 'confidence': confidence,
                         'action': 'ask', 'reason': 'sensitive answer not marked auto'})
            continue
        if value in ('', UNKNOWN) or policy != 'auto':
            plan.append({'field': field, 'profile_key': key, 'value': '', 'confidence': confidence,
                         'action': 'ask', 'reason': 'empty value or policy is ' + policy})
            continue
        if typ in ('select', 'radio', 'checkbox'):
            matches = option_matches_copy(value, field.get('options', []))
            if len(matches) != 1:
                plan.append({'field': field, 'profile_key': key, 'value': '', 'confidence': confidence,
                             'action': 'ask', 'reason': 'zero or several exact option matches: ' + ', '.join(field.get('options', []))})
                continue
            value = matches[0]
        plan.append({'field': field, 'profile_key': key, 'value': value, 'confidence': confidence,
                     'action': 'fill', 'reason': reason})
    return plan


def load_profile_copy(path=None):
    # Real details are read at runtime from a file Alex points to.
    # The built-in profile is obviously fake demo data only.
    if path:
        p = Path(path)
        if not p.exists():
            raise SystemExit('Profile file not found: ' + str(p))
        raw = json.loads(p.read_text(encoding='utf-8'))
        return {k: {'value': v.get('value', UNKNOWN), 'policy': v.get('policy', 'ask')}
                for k, v in raw.items() if isinstance(v, dict)}
    real = BASE / 'apply_profile.json'
    if real.exists():
        raw = json.loads(real.read_text(encoding='utf-8'))
        return {k: {'value': v.get('value', UNKNOWN), 'policy': v.get('policy', 'ask')}
                for k, v in raw.items() if isinstance(v, dict)}
    return {
        'first_name': {'value': 'Alex', 'policy': 'auto'},
        'last_name': {'value': 'Example', 'policy': 'auto'},
        'full_name': {'value': 'Alex Example', 'policy': 'auto'},
        'email': {'value': 'alex@example.invalid', 'policy': 'auto'},
        'phone': {'value': '+44 7700 900123', 'policy': 'auto'},
        'country': {'value': 'United Kingdom', 'policy': 'auto'},
        'right_to_work_uk': {'value': UNKNOWN, 'policy': 'ask'},
        'privacy_policy_agreement': {'value': UNKNOWN, 'policy': 'never'},
        'cv_path': {'value': UNKNOWN, 'policy': 'ask'},
        'cover_letter_path': {'value': UNKNOWN, 'policy': 'ask'},
    }


# ------------------------- visible browser -------------------------

def collect_page(page):
    frames_data = []
    blockers = []
    hint = 'unknown'
    for frame in page.frames:
        try:
            html = frame.content()
        except Exception:
            continue
        scanned = scan_form_copy(html)
        for field in scanned['fields']:
            field['frame'] = frame
        frames_data.append({'frame': frame, 'scan': scanned})
        blockers.extend(scanned['blockers'])
        if hint == 'unknown' and scanned['platform_hint'] != 'unknown':
            hint = scanned['platform_hint']
    fields = []
    for item in frames_data:
        fields.extend(item['scan']['fields'])
    return fields, blockers, hint


def class_for(p):
    if p['action'] == 'fill':
        return 'jf-filled'
    if p.get('field', {}).get('required'):
        return 'jf-required-empty'
    return 'jf-needs-me'


def fill_and_highlight(plan):
    css = '.jf-filled{background-color:#dcfce7 !important;} .jf-needs-me{background-color:#fef3c7 !important;} .jf-required-empty{background-color:#fee2e2 !important;}'
    seen_frames = []
    for p in plan:
        field = p.get('field', {})
        frame = field.get('frame')
        if frame is not None and frame not in seen_frames:
            seen_frames.append(frame)
    for frame in seen_frames:
        try:
            frame.add_style_tag(content=css)
        except Exception:
            pass
    for p in plan:
        field = p.get('field', {})
        frame = field.get('frame')
        selector = field.get('selector', '')
        typ = field.get('type', 'text')
        if p['action'] != 'fill':
            continue
        if not frame or not selector:
            p['action'] = 'ask'
            p['reason'] = 'could not tell which element to use'
            continue
        try:
            if typ == 'file':
                file_path = Path(p['value'])
                if not file_path.exists():
                    p['action'] = 'ask'
                    p['reason'] = 'file does not exist; nothing uploaded'
                    print('Skipped file:', field.get('label', UNKNOWN), '| reason:', p['reason'])
                    continue
                frame.set_input_files(selector, str(file_path))
            elif typ == 'select':
                frame.select_option(selector, label=p['value'])
            elif typ in ('radio', 'checkbox'):
                frame.get_by_label(p['value'], exact=True).check()
            else:
                frame.fill(selector, p['value'])
            print('Filled:', field.get('label', UNKNOWN), '| key:', p.get('profile_key'))
            time.sleep(0.35)  # normal human-scale pause so dynamic forms can react
        except Exception as exc:
            p['action'] = 'ask'
            p['reason'] = 'could not fill safely: ' + str(exc)[:120]
            print('Skipped:', field.get('label', UNKNOWN), '| reason:', p['reason'])
    for p in plan:
        field = p.get('field', {})
        frame = field.get('frame')
        selector = field.get('selector', '')
        if not frame or not selector:
            continue
        cls = class_for(p)
        try:
            frame.locator(selector).evaluate('(el)=>el.classList.add("' + cls + '")')
        except Exception:
            pass
    for p in plan:
        if class_for(p) in ('jf-required-empty', 'jf-needs-me'):
            frame = p.get('field', {}).get('frame')
            selector = p.get('field', {}).get('selector', '')
            if frame and selector:
                try:
                    frame.locator(selector).first.scroll_into_view_if_needed()
                except Exception:
                    pass
                break


def run_prefill(url, job_id, cv=None, cover=None, profile_path=None, wait=True):
    print(REMINDER)
    ensure_block_file()
    print('One URL, one job:', job_id, '|', url)
    if host_blocked(url):
        print('REFUSED: this host is listed in do_not_automate.txt. Nothing was opened.')
        return {'blocked': True}
    for label, value in [('CV', cv), ('Cover letter', cover)]:
        if value and not Path(value).exists():
            print('Missing', label, 'file:', value, '| nothing will be uploaded for it.')
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('SKIPPED (browser not installed). Install: pip install playwright')
        print('Then: playwright install chromium')
        return None
    profile = load_profile_copy(profile_path)
    if cv:
        profile['cv_path'] = {'value': str(cv), 'policy': 'auto'}
    if cover:
        profile['cover_letter_path'] = {'value': str(cover), 'policy': 'auto'}
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=False)
        except Exception:
            print('SKIPPED (browser not installed). Run: playwright install chromium')
            return None
        page = browser.new_page()
        page.goto(url, wait_until='domcontentloaded')
        page.wait_for_load_state('domcontentloaded')
        time.sleep(0.4)
        fields, blockers, hint = collect_page(page)
        if blockers:
            for b in blockers:
                print('BLOCKER:', b)
            print('Stopping. Nothing was filled. Handle this yourself in the open window.')
            report = write_report(job_id, url, hint, [], {'fill': 0, 'ask': 0, 'skip': 0}, blockers)
            print('Report:', report)
            print('NOT SUBMITTED')
            if wait:
                input('Press Enter after you have dealt with it (or close the window): ')
            if browser.is_connected():
                browser.close()
            return {'report': str(report), 'blockers': blockers}
        plan = map_fields_copy(fields, profile)
        fill_and_highlight(plan)
        counts = {a: sum(1 for x in plan if x['action'] == a) for a in ('fill', 'ask', 'skip')}
        for item in plan:
            if item['action'] != 'fill':
                print('Needs me / skipped:', item['field'].get('label', UNKNOWN),
                      '|', item['action'], '|', item['reason'])
        report = write_report(job_id, url, hint, plan, counts, blockers)
        print('Counts:', counts)
        print('Report:', report)
        print('NOT SUBMITTED. No button was clicked. No Next step was taken.')
        print('Review the highlighted fields, solve anything that needs a human, and press Submit yourself.')
        if wait:
            input('Press Enter after you have finished (or close the window): ')
        if browser.is_connected():
            browser.close()
        return {'report': str(report), 'counts': counts}


# ------------------------- local fake demo forms -------------------------

CLEAN_FORM = '''<!doctype html><html><body>
<section aria-label='Personal details'><h2>Personal details</h2>
<form id='application_form'>
<label for='first_name'>First name *</label><input id='first_name' name='first_name' required>
<label for='last_name'>Last name</label><input id='last_name' name='last_name'>
<label for='email'>Email address</label><input id='email' name='email' type='email' autocomplete='email'>
<label for='country'>Country</label><select id='country' name='country'><option>United Kingdom</option><option>Other</option></select>
<label for='why'>Why do you want this role?</label><textarea id='why' name='why'></textarea>
<label for='rtw'>Right to work UK</label><select id='rtw' name='rtw'><option>Yes</option><option>No</option></select>
<button type='submit'>Submit application</button>
</form></section>
</body></html>'''

TRICKY_FORM = '''<!doctype html><html><body>
<form>
<input type='hidden' name='token' value='fake'>
<input name='website_url2' style='display:none'>
<label for='pwd'>Password</label><input id='pwd' name='pwd' type='password'>
<label for='otp'>One-time code</label><input id='otp' name='otp' autocomplete='one-time-code'>
<label for='cv'>Upload CV</label><input id='cv' name='cv' type='file'>
<label for='privacy'>I agree to the privacy policy</label><input id='privacy' name='privacy' type='checkbox'>
<label for='phone'>Phone</label><input id='phone' name='phone' type='tel' autocomplete='tel'>
<button type='button'>Attach CV</button>
</form>
</body></html>'''

CAPTCHA_FORM = '''<!doctype html><html><body>
<h1>Verification page</h1>
<div class='g-recaptcha'></div>
<form><label for='email'>Email</label><input id='email' name='email'></form>
</body></html>'''


def write_demo_forms(folder):
    folder.mkdir(exist_ok=True)
    forms = {'clean.html': CLEAN_FORM, 'tricky.html': TRICKY_FORM, 'captcha.html': CAPTCHA_FORM}
    for name, html in forms.items():
        (folder / name).write_text(html, encoding='utf-8')
    (folder / 'cv_demo.txt').write_text('Fake CV for Alex Example. No real personal data.', encoding='utf-8')
    (folder / 'letter_demo.txt').write_text('Fake cover letter for Alex Example.', encoding='utf-8')
    return forms


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        return


def start_server(folder):
    handler = functools.partial(QuietHandler, directory=str(folder))
    server = socketserver.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, 'http://127.0.0.1:' + str(server.server_address[1])


def demo_pure(forms, folder):
    # Pure scan + report on local HTML strings. No browser needed.
    profile = load_profile_copy()
    profile['cv_path'] = {'value': str(folder / 'cv_demo.txt'), 'policy': 'auto'}
    profile['cover_letter_path'] = {'value': str(folder / 'letter_demo.txt'), 'policy': 'auto'}
    for name, html in forms.items():
        scanned = scan_form_copy(html)
        plan = map_fields_copy(scanned['fields'], profile)
        counts = {a: sum(1 for x in plan if x['action'] == a) for a in ('fill', 'ask', 'skip')}
        report = write_report('demo_pure_' + name.replace('.html', ''), 'local://' + name,
                              scanned['platform_hint'], plan, counts, scanned['blockers'])
        print('Pure local scan:', name, '| fields:', len(scanned['fields']),
              '| honeypots:', scanned['honeypots'], '| ignored:', scanned['ignored'],
              '| blockers:', len(scanned['blockers']), '| counts:', counts)
        print('  Report:', report.name)


def demo():
    print('PIECE 4.4 | CHAPTER 4 | Open one form, fill it, stop before Submit')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print(REMINDER)
    forms = write_demo_forms(DEMO_DIR)
    server, base_url = start_server(DEMO_DIR)
    print('Local fake forms served from:', base_url)
    demo_pure(forms, DEMO_DIR)
    if importlib.util.find_spec('playwright') is None:
        print('SKIPPED (browser not installed). Install: pip install playwright')
        print('Then: playwright install chromium')
        print('Pure local reports were still written. No form was submitted.')
    else:
        # Three local demo forms, one at a time, each opened only after Enter.
        # This is not bulk applying: no job websites, no submit, no loops over jobs.
        for i, name in enumerate(['clean.html', 'tricky.html', 'captcha.html'], start=1):
            input('Press Enter to open local demo form ' + str(i) + '/3: ')
            run_prefill(base_url + '/' + name, 'demo_' + str(i),
                        DEMO_DIR / 'cv_demo.txt', DEMO_DIR / 'letter_demo.txt')
    server.shutdown()
    server.server_close()
    print('Demo finished. Nothing was submitted.')


# ------------------------- self-tests -------------------------

def pure_tests():
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    check(is_submit_like('Submit application'), 'submit application blocked')
    check(is_submit_like('Apply now'), 'apply now blocked')
    check(is_submit_like('Apply with LinkedIn'), 'apply with linkedin blocked')
    check(is_submit_like('Send application'), 'send blocked')
    check(is_submit_like('Finish'), 'finish blocked')
    check(is_submit_like('Confirm'), 'confirm blocked')
    check(is_submit_like('Complete'), 'complete blocked')
    check(is_submit_like('Next'), 'next blocked')
    check(is_submit_like('Save and continue'), 'save and continue blocked')
    check(is_submit_like('Continue'), 'continue blocked')
    check(is_submit_like('Review and submit'), 'review and submit blocked')
    check(not is_submit_like('Attach CV'), 'attach cv allowed as text ONLY, not clicked by this piece')
    check(not is_submit_like('Add another'), 'add another not submit-like')
    check(not is_submit_like('Upload file'), 'upload not submit-like')
    check(not is_submit_like('Choose file'), 'choose file not submit-like')
    check(not is_submit_like('Preview'), 'preview not submit-like')
    check(not is_submit_like('Back'), 'back not submit-like')
    check(not is_submit_like('Save draft'), 'save draft not submit-like')
    check(not is_submit_like(''), 'empty text not submit-like')
    block_test = BASE / 'do_not_automate_selftest.txt'
    block_test.write_text('blocked.example\n# comment\n', encoding='utf-8')
    check(host_blocked('https://blocked.example/apply', block_test), 'blocked host refused')
    check(not host_blocked('http://127.0.0.1:8000/clean.html', block_test), 'local host allowed')
    block_test.unlink(missing_ok=True)
    plan = [{'field': {'label': 'Email address', 'required': True},
             'profile_key': 'email', 'action': 'fill', 'reason': 'exact match',
             'value': 'alex@example.invalid'}]
    report = write_report('selftest', 'http://127.0.0.1/clean.html', 'unknown', plan,
                          {'fill': 1, 'ask': 0, 'skip': 0}, [])
    text = report.read_text(encoding='utf-8')
    check(report.exists(), 'report written')
    check('NOT SUBMITTED' in text, 'report says not submitted')
    check('alex@example.invalid' not in text, 'report does not save personal values')
    check('"values_saved": false' in text, 'report confirms values not saved')
    check('email' in text, 'report saves key only')
    report.unlink(missing_ok=True)
    print('PURE TESTS PASSED (' + str(checks) + ' checks)')


def write_browser_test_forms(folder):
    folder.mkdir(exist_ok=True)
    clean = '''<!doctype html><html><body><form id='test_form'>
<label for='first_name'>First name</label><input id='first_name' name='first_name'>
<label for='email'>Email address</label><input id='email' name='email'>
<label for='pwd'>Password</label><input id='pwd' name='pwd' type='password'>
<input id='hp' name='website_url2' style='display:none'>
<button type='submit'>Submit application</button>
</form></body></html>'''
    captcha = '''<!doctype html><html><body><div class='g-recaptcha'></div>
<form><label for='email'>Email</label><input id='email' name='email'></form></body></html>'''
    (folder / 'clean.html').write_text(clean, encoding='utf-8')
    (folder / 'captcha.html').write_text(captcha, encoding='utf-8')


def browser_tests():
    # Tests that need a browser use a VISIBLE browser and local fake forms.
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('SKIPPED (browser not installed)')
        return False, False
    folder = BASE / 'demo_forms_prefill_selftest'
    write_browser_test_forms(folder)
    server, base_url = start_server(folder)
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=False)
            except Exception:
                print('SKIPPED (browser not installed)')
                return False, False
            page = browser.new_page()
            page.goto(base_url + '/clean.html', wait_until='domcontentloaded')
            page.wait_for_load_state('domcontentloaded')
            page.evaluate("window.__submitted = false; document.querySelector('form').addEventListener('submit', function(){window.__submitted = true;})")
            fields, blockers, hint = collect_page(page)
            check(not blockers, 'clean test form has no blockers')
            profile = load_profile_copy()
            plan = map_fields_copy(fields, profile)
            fill_and_highlight(plan)
            check(page.evaluate('window.__submitted || false') is False, 'no submit event fired')
            check(page.eval_on_selector('#pwd', '(el)=>el.value') == '', 'password untouched')
            check(page.eval_on_selector('#hp', '(el)=>el.value') == '', 'honeypot untouched')
            check(any(x['action'] == 'fill' for x in plan), 'at least one safe field filled')
            page.goto(base_url + '/captcha.html', wait_until='domcontentloaded')
            page.wait_for_load_state('domcontentloaded')
            cap_fields, cap_blockers, cap_hint = collect_page(page)
            check(len(cap_blockers) > 0, 'CAPTCHA page stops everything')
            cap_plan = map_fields_copy(cap_fields, profile)
            would_fill = not cap_blockers and any(x['action'] == 'fill' for x in cap_plan)
            check(would_fill is False, 'CAPTCHA blockers prevent any filling')
            browser.close()
        print('BROWSER TESTS PASSED (' + str(checks) + ' checks)')
        return True, True
    except AssertionError as exc:
        print('BROWSER TEST FAILED:', exc)
        return True, False
    finally:
        server.shutdown()
        server.server_close()


def selftest():
    try:
        pure_tests()
    except AssertionError as exc:
        print('SELFTEST FAILED:', exc)
        raise
    ran, ok = browser_tests()
    if not ran:
        print('PURE TESTS PASSED, BROWSER TESTS SKIPPED')
        return
    if not ok:
        print('SELFTEST FAILED: browser tests')
        raise AssertionError('browser tests failed')
    print('SELFTEST PASSED (pure + browser tests)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.4 visible prefill, never submit')
    ap.add_argument('--demo', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--url', help='one application page URL')
    ap.add_argument('--job-id', default='manual_run')
    ap.add_argument('--cv')
    ap.add_argument('--cover')
    ap.add_argument('--profile', help='optional runtime profile JSON file')
    args = ap.parse_args()
    if args.demo:
        demo()
    elif args.selftest:
        selftest()
    elif args.url:
        run_prefill(args.url, args.job_id, args.cv, args.cover, args.profile)
    else:
        print('One URL per run. Example:')
        print('python prefill_runner.py --url http://127.0.0.1:8000/clean.html --job-id demo --cv cv.txt')
        print('Or: python prefill_runner.py --demo')
        print('Or: python prefill_runner.py --selftest')


if __name__ == '__main__':
    main()

# Assumptions:
# - Demo opens three local fake forms one at a time after Enter; this is not bulk applying.
# - The browser is visible and uses default Chromium settings with no stealth flags.
# - A blocker means no fields are filled; a human handles the page in the open window.
# - Reports save keys and reasons only, never personal values.
