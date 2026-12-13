\"\"\"
=====================================================================
PIECE 4.2  -  CHAPTER 4: Applying and Tracking
REQUIREMENT: Read an application form's HTML and list its fields
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python scan_form_html.py --demo     |     python scan_form_html.py --selftest
Depends on: nothing
=====================================================================
\"\"\"
# Pure HTML parsing only. No browser, no network, no live job websites.
# Extra library: beautifulsoup4 is on the allowed list.
# If needed: pip install beautifulsoup4

import argparse
import re
from pathlib import Path

try:
    from bs4 import BeautifulSoup
except ImportError:
    raise SystemExit('This piece needs beautifulsoup4. Install: pip install beautifulsoup4')

BASE = Path(__file__).resolve().parent
DEMO_DIR = BASE / 'demo_forms'
UNKNOWN = '_unknown_'
HONEYPOT_NAMES = {'website_url2', 'bot_field', 'honeypot', 'hp_field', 'contact_email2'}


def clean_text(value, limit=120):
    text = ' '.join(str(value or '').split())
    return text[:limit]


def norm(value):
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', str(value or '').lower()).split())


def hidden_by_style(tag):
    for node in [tag] + list(tag.parents)[:3]:
        style = (node.get('style') or '').lower().replace(' ', '')
        if not style:
            continue
        if 'display:none' in style or 'visibility:hidden' in style:
            return True
        if 'position:absolute' in style and ('left:-' in style or 'top:-' in style):
            return True
    return False


def is_honeypot(tag):
    name = (tag.get('name') or tag.get('id') or '').lower()
    if name in HONEYPOT_NAMES or 'honeypot' in name or 'bot_field' in name:
        return True
    if (tag.get('aria-hidden') or '').lower() == 'true':
        return True
    if hidden_by_style(tag):
        return True
    for parent in list(tag.parents)[:3]:
        if (parent.get('aria-hidden') or '').lower() == 'true':
            return True
    return False


def find_label(tag, soup):
    # Label order asked for in the brief: for=, wrapping label,
    # aria-labelledby, aria-label, placeholder, nearest preceding text.
    tag_id = tag.get('id')
    if tag_id:
        label = soup.find('label', attrs={'for': tag_id})
        if label and clean_text(label.get_text(' ', strip=True)):
            return clean_text(label.get_text(' ', strip=True))
    wrapping = tag.find_parent('label')
    if wrapping and clean_text(wrapping.get_text(' ', strip=True)):
        return clean_text(wrapping.get_text(' ', strip=True))
    labelledby = tag.get('aria-labelledby')
    if labelledby:
        parts = []
        for ref in labelledby.split():
            node = soup.find(id=ref)
            if node:
                parts.append(clean_text(node.get_text(' ', strip=True)))
        text = clean_text(' '.join(parts))
        if text:
            return text
    aria = clean_text(tag.get('aria-label'))
    if aria:
        return aria
    placeholder = clean_text(tag.get('placeholder'))
    if placeholder:
        return placeholder
    container = tag.find_parent(['div', 'fieldset', 'section', 'form']) or tag.parent
    for node in tag.find_all_previous(['p', 'span', 'h1', 'h2', 'h3', 'h4', 'legend', 'label']):
        if container == node.parent or container in list(node.parents):
            text = clean_text(node.get_text(' ', strip=True))
            if text:
                return text
    return UNKNOWN


def find_section(tag):
    section = tag.find_parent('section')
    if section:
        heading = section.find(['h1', 'h2', 'h3', 'legend'])
        if heading and clean_text(heading.get_text(' ', strip=True)):
            return clean_text(heading.get_text(' ', strip=True))
        if section.get('aria-label'):
            return clean_text(section.get('aria-label'))
    fieldset = tag.find_parent('fieldset')
    if fieldset:
        legend = fieldset.find('legend')
        if legend and clean_text(legend.get_text(' ', strip=True)):
            return clean_text(legend.get_text(' ', strip=True))
    return UNKNOWN


def group_label_for(tag, soup, label):
    fieldset = tag.find_parent('fieldset')
    if fieldset:
        legend = fieldset.find('legend')
        if legend and clean_text(legend.get_text(' ', strip=True)):
            return clean_text(legend.get_text(' ', strip=True))
    for node in tag.find_all_previous(['p', 'h1', 'h2', 'h3', 'legend']):
        text = clean_text(node.get_text(' ', strip=True))
        if text:
            return text
    return label if label != UNKNOWN else UNKNOWN


def field_type(tag):
    signals = ' '.join([tag.get('name') or '', tag.get('id') or '',
                        tag.get('autocomplete') or '', tag.get('placeholder') or '']).lower()
    raw_type = (tag.get('type') or '').lower()
    if any(x in signals for x in ['otp', 'one-time', 'one time', 'verification code', 'security code', '2fa']):
        return 'otp'
    if raw_type == 'password':
        return 'password'
    if tag.name == 'textarea':
        return 'textarea'
    if tag.name == 'select':
        return 'select'
    if raw_type in ('hidden', 'radio', 'checkbox', 'file', 'date', 'number', 'email', 'tel', 'text'):
        return raw_type
    if raw_type in ('submit', 'button', 'reset', 'image'):
        return 'button'
    return 'text'


def is_required(tag, label_text):
    if tag.has_attr('required'):
        return True
    if (tag.get('aria-required') or '').lower() == 'true':
        return True
    return '*' in label_text


def platform_hint(html, soup):
    low = html.lower()
    if 'application_form' in low or 'greenhouse' in low:
        return 'greenhouse'
    if 'lever-application' in low or ('application-form' in low and 'postings' in low):
        return 'lever'
    if 'ashby' in low:
        return 'ashby'
    return 'unknown'


def detect_blockers(html, soup):
    low = html.lower()
    text = clean_text(soup.get_text(' ', strip=True)).lower()
    blockers = []
    if any(marker in low for marker in ['g-recaptcha', 'h-captcha', 'cf-turnstile', 'captcha']):
        blockers.append('CAPTCHA or challenge element found. A human must handle it.')
    password = soup.find('input', attrs={'type': 'password'})
    if password and any(word in text for word in ['log in', 'login', 'sign in']):
        blockers.append('Login form found. Alex must log in himself in the open window.')
    if any(word in text for word in ['verification page', 'verify your email', 'one-time code', 'access denied', 'verification code']):
        blockers.append('Verification or access-denied page found. A human must handle it.')
    if soup.find(attrs={'autocomplete': 'one-time-code'}):
        blockers.append('One-time-code field found. A human must handle it.')
    return blockers


def scan_form(html):
    # Returns a plain dict. No browser, no network, no other piece.
    soup = BeautifulSoup(html, 'html.parser')
    blockers = detect_blockers(html, soup)
    fields = []
    groups = {}
    honeypots = 0
    ignored = 0
    tags = soup.find_all(['input', 'select', 'textarea'])
    for position, tag in enumerate(tags):
        if is_honeypot(tag):
            honeypots += 1
            continue
        raw_type = (tag.get('type') or '').lower()
        if raw_type == 'hidden' or tag.has_attr('hidden'):
            ignored += 1
            continue
        typ = field_type(tag)
        if typ == 'button':
            ignored += 1
            continue
        label = find_label(tag, soup)
        name = tag.get('name') or tag.get('id') or ''
        required = is_required(tag, label)
        options = []
        if tag.name == 'select':
            options = [clean_text(o.get_text(' ', strip=True) or o.get('value', ''))
                       for o in tag.find_all('option')]
        if typ in ('radio', 'checkbox'):
            gkey = (name, typ)
            option_label = label if label != UNKNOWN else (tag.get('value') or UNKNOWN)
            if gkey not in groups:
                glabel = group_label_for(tag, soup, label)
                descriptor = {
                    'id': tag.get('id') or '', 'name': name, 'type': typ,
                    'label': glabel, 'placeholder': tag.get('placeholder') or '',
                    'aria_label': tag.get('aria-label') or '', 'required': required,
                    'options': [], 'group_label': glabel,
                    'section': find_section(tag), 'autocomplete': tag.get('autocomplete') or '',
                    'position': position,
                }
                groups[gkey] = descriptor
                fields.append(descriptor)
            group = groups[gkey]
            if option_label not in group['options']:
                group['options'].append(option_label)
            if required:
                group['required'] = True
            continue
        fields.append({
            'id': tag.get('id') or '', 'name': name, 'type': typ,
            'label': label, 'placeholder': tag.get('placeholder') or '',
            'aria_label': tag.get('aria-label') or '', 'required': required,
            'options': options, 'group_label': '',
            'section': find_section(tag), 'autocomplete': tag.get('autocomplete') or '',
            'position': position,
        })
    return {
        'fields': fields, 'blockers': blockers, 'honeypots': honeypots,
        'ignored': ignored, 'platform_hint': platform_hint(html, soup),
    }


GREENHOUSE_FORM = '''<!doctype html>
<html><body>
<section aria-label='Personal details'><h2>Personal details</h2>
<form id='application_form'>
<label for='first_name'>First name *</label>
<input id='first_name' name='first_name' type='text' autocomplete='given-name'>
<label for='email'>Email address</label>
<input id='email' name='email' type='email' aria-required='true' autocomplete='email'>
<label for='stage'>Preferred stage</label>
<select id='stage' name='stage'><option>Assessment centre</option><option>Interview</option></select>
<fieldset><legend>Do you need an adjustment?</legend>
<input id='adj_y' name='adjustment' type='radio' value='Yes'><label for='adj_y'>Yes</label>
<input id='adj_n' name='adjustment' type='radio' value='No'><label for='adj_n'>No</label>
</fieldset>
</form></section>
<script src='/greenhouse.js'></script>
</body></html>'''

LEVER_FORM = '''<!doctype html>
<html><body>
<div class='lever-application application-form' data-postings='1'>
<label>Last name <input name='last_name' type='text' autocomplete='family-name'></label>
<input id='phone' name='phone' type='tel' aria-label='Mobile number'>
<input id='city' name='city' type='text' placeholder='Town or city'>
<fieldset><legend>Locations you would consider</legend>
<input name='locations' type='checkbox' value='London'><label>London</label>
<input name='locations' type='checkbox' value='Manchester'><label>Manchester</label>
</fieldset>
</div>
</body></html>'''

ASHBY_FORM = '''<!doctype html>
<html><body>
<form data-ashby='application'>
<span id='start_label'>Earliest start date</span>
<input id='start' name='start' type='date' aria-labelledby='start_label'>
<label for='cv'>Upload CV</label><input id='cv' name='cv' type='file'>
</form>
</body></html>'''

MESSY_FORM = '''<!doctype html>
<html><body>
<section id='unknown_section'><input id='mystery' name='mystery'></section>
<form>
<input type='hidden' name='token' value='fake'>
<input name='website_url2' style='display:none' value=''>
<input name='bot_field' aria-hidden='true'>
<label for='pwd'>Password</label><input id='pwd' name='pwd' type='password'>
<label for='code'>One-time code</label><input id='code' name='code' autocomplete='one-time-code'>
<div class='g-recaptcha'></div>
<button type='submit'>Submit application</button>
</form>
</body></html>'''


def demo():
    DEMO_DIR.mkdir(exist_ok=True)
    forms = {
        'greenhouse_like.html': GREENHOUSE_FORM,
        'lever_like.html': LEVER_FORM,
        'ashby_like.html': ASHBY_FORM,
        'messy_generic.html': MESSY_FORM,
    }
    print('PIECE 4.2 | CHAPTER 4 | Read an application form HTML and list its fields')
    print('Stand-alone piece. It is not the app. It does only this one requirement.')
    print('Wrote four local fake forms to:', DEMO_DIR.name)
    for filename, html in forms.items():
        (DEMO_DIR / filename).write_text(html, encoding='utf-8')
        result = scan_form(html)
        print(filename, '| fields:', len(result['fields']),
              '| honeypots:', result['honeypots'], '| ignored:', result['ignored'],
              '| hint:', result['platform_hint'], '| blockers:', len(result['blockers']))
        for field in result['fields']:
            print('  ', field['type'], field['name'] or field['id'],
                  '| label:', field['label'], '| options:', field['options'])
        for blocker in result['blockers']:
            print('   BLOCKER:', blocker)


def selftest():
    checks = 0
    def check(ok, label):
        nonlocal checks
        assert ok, label
        checks += 1
    label_html = '''<!doctype html><html><body>
<section id='unknown_section'><input id='zzz' name='zzz'></section>
<div id='main'>
<label for='fn'>First name</label><input id='fn' name='fn' required>
<label>Last name <input id='ln' name='ln'></label>
<span id='eml_lbl'>Email address</span><input id='eml' name='eml' aria-labelledby='eml_lbl' aria-required='true'>
<input id='ph' name='ph' aria-label='Phone'>
<input id='town' name='town' placeholder='Town'>
<p>Starred label *</p><input id='star' name='star'>
<div><p>Postcode</p><input id='pc' name='pc'></div>
<fieldset><legend>Right to work</legend>
<input id='rtw_y' name='rtw' type='radio' value='Yes'><label for='rtw_y'>Yes</label>
<input id='rtw_n' name='rtw' type='radio' value='No'><label for='rtw_n'>No</label>
</fieldset>
<select id='country' name='country'><option>United Kingdom</option><option>Other</option></select>
<section aria-label='Extra'><input id='otp' name='otp' autocomplete='one-time-code'></section>
</div></body></html>'''
    r = scan_form(label_html)
    by_id = {f['id']: f for f in r['fields']}
    check(by_id['fn']['label'] == 'First name', 'label for= works')
    check(by_id['ln']['label'].startswith('Last name'), 'wrapping label works')
    check(by_id['eml']['label'] == 'Email address', 'aria-labelledby works')
    check(by_id['ph']['label'] == 'Phone', 'aria-label works')
    check(by_id['town']['label'] == 'Town', 'placeholder works')
    check(by_id['pc']['label'] == 'Postcode', 'nearest preceding text works')
    check(by_id['zzz']['label'] == UNKNOWN, 'fallback is _unknown_')
    check(by_id['fn']['required'] is True, 'required attribute works')
    check(by_id['eml']['required'] is True, 'aria-required works')
    check(by_id['star']['required'] is True, 'asterisk label works')
    radios = [f for f in r['fields'] if f['type'] == 'radio']
    check(len(radios) == 1, 'radio group returns one descriptor')
    check(radios[0]['options'] == ['Yes', 'No'], 'radio options collected')
    check(radios[0]['group_label'] == 'Right to work', 'radio group label from legend')
    check(by_id['country']['options'] == ['United Kingdom', 'Other'], 'select options collected')
    check(by_id['country']['type'] == 'select', 'select type recognised')
    check(by_id['otp']['type'] == 'otp', 'one-time code marked otp')
    gh = scan_form(GREENHOUSE_FORM)
    check(gh['platform_hint'] == 'greenhouse', 'greenhouse hint')
    check(any(f['autocomplete'] == 'given-name' for f in gh['fields']), 'autocomplete captured')
    lv = scan_form(LEVER_FORM)
    check(lv['platform_hint'] == 'lever', 'lever hint')
    check(any(f['type'] == 'checkbox' and f['options'] == ['London', 'Manchester'] for f in lv['fields']), 'checkbox group options')
    ash = scan_form(ASHBY_FORM)
    check(ash['platform_hint'] == 'ashby', 'ashby hint')
    messy = scan_form(MESSY_FORM)
    check(messy['platform_hint'] == 'unknown', 'unknown platform hint')
    check(messy['honeypots'] >= 2, 'honeypots counted')
    check(messy['ignored'] >= 2, 'hidden inputs and buttons ignored')
    check(not any(f['name'] in HONEYPOT_NAMES for f in messy['fields']), 'honeypots never fillable')
    check(any(f['type'] == 'password' for f in messy['fields']), 'password reported as password, never fillable')
    check(any('CAPTCHA' in b for b in messy['blockers']), 'CAPTCHA detected')
    check(any('One-time-code' in b for b in messy['blockers']), 'one-time code blocker detected')
    check(not any(f['type'] == 'button' for f in messy['fields']), 'buttons not fillable')
    check(isinstance(messy['fields'][0]['position'], int), 'position is an integer')
    print('SELFTEST PASSED (' + str(checks) + ' checks)')


def main():
    ap = argparse.ArgumentParser(description='PIECE 4.2 stand-alone form scanner')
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
        print('Try: python scan_form_html.py --demo')
        print('Or:  python scan_form_html.py --selftest')


if __name__ == '__main__':
    main()

# Assumptions:
# - 'Nearest preceding text' means the nearest text element inside the same div, fieldset, section or form.
# - platform_hint is only a hint from markers; it is never treated as a fact.
# - Hidden inputs and buttons are counted in ignored, not returned as fillable fields.
