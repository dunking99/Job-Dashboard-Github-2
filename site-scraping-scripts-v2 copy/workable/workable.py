import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    import common
except ModuleNotFoundError as exc:
    if exc.name == 'common':
        print('ERROR: common.py is missing from the folder above this connector.', file=sys.stderr, flush=True)
        sys.exit(1)
    raise

import argparse
import contextlib
import csv
import datetime as dt
import io
import json
import math
import re
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlparse as parse_url
from urllib.parse import quote
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from unittest.mock import patch
try:
    from bs4 import BeautifulSoup
except ModuleNotFoundError:
    print('ERROR: install beautifulsoup4 with: python -m pip install beautifulsoup4', file=sys.stderr, flush=True)
    sys.exit(1)

SOURCE = 'workable'
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, 'workable.sqlite')
CSV_FILE = os.path.join(HERE, 'workable_jobs.csv')
UA = 'PersonalJobFinder/1.0 (personal use)'
MIN_DELAY = 0.5
_DELAY = MIN_DELAY
_UK_ONLY = False  # set by --uk-only: ask the API for GB jobs only
_LAST = None
KEYS = {'job_id','source','title','company','location','salary','description','posted_date','closing_date','job_url','apply_url','raw_record'}
LIST_SAMPLE = r'''{"id":6037118,"shortcode":"A57043FDA8","title":"Junior Technical Project Manager - Engine by Starling","remote":false,"location":{"city":"London","country":"United Kingdom","countryCode":"GB","region":"England"},"locations":[{"city":"London","country":"United Kingdom","countryCode":"GB","hidden":false,"region":"England"}],"state":"published","isInternal":false,"code":"IC3","published":"2026-11-03T00:00:00.000Z","type":"full","language":"en","department":["Engine by Starling","Technology"],"accountUid":"e38f5710-8c23-45fa-b817-25db4de2b59a","approvalStatus":"approved","workplace":"hybrid"}'''
MESSY_SAMPLE = r'''{"id":6240364,"shortcode":"EB69241DF2","title":"Red Team Operator (Cyber Resilience)","remote":false,"location":{"city":"London","country":"United Kingdom","countryCode":"GB","region":"England"},"locations":[{"city":"London","country":"United Kingdom","countryCode":"GB","hidden":false,"region":"England"},{"city":"Manchester","country":"United Kingdom","countryCode":"GB","hidden":false,"region":"England"},{"city":"Cardiff","country":"United Kingdom","countryCode":"GB","hidden":false,"region":"Wales"},{"city":"Southampton","country":"United Kingdom","countryCode":"GB","hidden":false,"region":"England"},{"city":"Dublin","country":"Ireland","countryCode":"IE","hidden":false,"region":"County Dublin"}],"state":"published","isInternal":false,"code":"IC4","published":"2026-11-02T00:00:00.000Z","type":"full","language":"en","department":["Technology","Technology Risk & Controls"],"accountUid":"e38f5710-8c23-45fa-b817-25db4de2b59a","approvalStatus":"approved","workplace":"hybrid"}'''
DETAIL_SAMPLE = '''{"shortcode":"A57043FDA8","title":"Junior Technical Project Manager - Engine by Starling","description":"<p>At Engine by Starling, we are on a mission to find and work with leading banks all around the world who have the ambition to build rapid growth businesses, on our technology.&nbsp;</p><p>Engine is ...","requirements":"<p><strong>Ideally you will have:</strong></p><ul><li>End-to-end Project or Programme Management experience, ideally within a technology or financial services environment.</li><li>Proven experience wo...","benefits":"<ul><li>33 days holiday (including public holidays, which you can take when it works best for you)</li><li>An extra day’s holiday for your birthday</li><li>Annual leave is increased with length of ser..."}'''

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

_NO_PROXY = ProxyHandler({})
_OPENER = build_opener(_NO_PROXY, NoRedirect())
urlopen = _OPENER.open

class CLIParser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f'{self.prog}: error: {message}\n')

class Blocked(Exception):
    pass

def clean_text(value):
    return str(value).strip() if value is not None and str(value).strip() else common.UNK

def iso(value):
    try:
        return dt.date.fromisoformat(str(value)[:10]).isoformat()
    except (TypeError, ValueError):
        return ''

def plain_html(value):
    soup = BeautifulSoup(value or '', 'html.parser')
    for tag in soup(['script','style']):
        tag.decompose()
    for tag in soup.find_all(['p','li','br','div','h1','h2','h3']):
        tag.insert_before('\n')
        if tag.name != 'br':
            tag.insert_after('\n')
    lines = [re.sub(r'\s+', ' ', x).strip() for x in soup.get_text().splitlines()]
    return '\n'.join(x for x in lines if x)

def parse_list_page(body, slug, company):
    data = json.loads(body)
    if not isinstance(data, dict) or not isinstance(data.get('results'), list) or not isinstance(data.get('total'), int):
        raise ValueError('Workable list is missing results or total')
    rows = []
    for record in data['results']:
        code = str(record.get('shortcode') or '').strip()
        if not code:
            raise ValueError('Workable list record is missing shortcode')
        places = []
        locations = record.get('locations') or ([record['location']] if record.get('location') else [])
        for place in locations:
            if not isinstance(place, dict):
                raise ValueError('Workable location is not an object')
            parts = [str(place.get(k) or '').strip() for k in ('city','country')]
            place_name = ', '.join(x for x in parts if x)
            if place_name and place_name not in places:
                places.append(place_name)
        if record.get('remote') is True and 'Remote' not in places:
            places.append('Remote')
        url = 'https://apply.workable.com/' + quote(slug, safe='') + '/j/' + quote(code, safe='') + '/'
        rows.append({'job_id':f'workable:{slug}:{code}','source':SOURCE,'title':clean_text(record.get('title')),
                     'company':clean_text(company or slug),'location':'; '.join(places) or common.UNK,
                     'salary':common.UNK,'description':common.UNK,'posted_date':iso(record.get('published')),
                     'closing_date':'','job_url':url,'apply_url':url,'raw_record':json.dumps(record, ensure_ascii=False)})
    return rows, data['total'], data.get('nextPage')

def parse_job_page(body, base_job):
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError('Workable detail is not an object')
    code = base_job['job_id'].rsplit(':', 1)[-1]
    if data.get('shortcode') and str(data['shortcode']) != code:
        raise ValueError('Workable detail shortcode does not match list')
    job = dict(base_job)
    pieces = [plain_html(data.get(k) or '') for k in ('description','requirements','benefits')]
    job['description'] = '\n'.join(x for x in pieces if x) or common.UNK
    return job

def fetch(url, method='GET', data=None):
    global _LAST
    parsed = parse_url(url)
    if parsed.scheme != 'https' or parsed.hostname not in ('apply.workable.com', 'jobs.workable.com'): raise ValueError('URL is outside the documented workable host')
    if parsed.hostname == 'jobs.workable.com':
        if parsed.path != '/api/v1/jobs': raise ValueError('URL is outside documented Workable API paths')
    elif not (parsed.path.startswith('/api/v3/accounts/') or parsed.path.startswith('/api/v2/accounts/')): raise ValueError('URL is outside documented Workable API paths')
    if _LAST is not None:
        wait = _DELAY - (time.monotonic() - _LAST)
        if wait > 0:
            time.sleep(wait)
    headers = {'User-Agent': UA}
    payload = None
    if data is not None:
        payload = json.dumps(data).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    req = Request(url, data=payload, headers=headers, method=method)
    _LAST = time.monotonic()
    try:
        with urlopen(req, timeout=30) as response:
            body = response.read().decode('utf-8', errors='replace')
    except HTTPError as exc:
        if exc.code in (403, 429, 503):
            raise Blocked(f'HTTP {exc.code}; stopping without retry') from exc
        if 300 <= exc.code < 400: raise ValueError(f'HTTP {exc.code} redirect not followed; destination not documented') from exc
        if exc.code == 404 and method == 'POST':
            return '{"results":[],"total":0}'
        raise
    if re.search(r'(?is)<title[^>]*>\s*(?:just a moment|verification|verify|access denied)|<h[12][^>]*>\s*(?:just a moment|verification required|verify (?:that )?you|access denied)|verify (?:that )?you are human|checking your browser', body):
        raise Blocked('Verification page detected; stopping without retry')
    return body

def save_row(conn, job):
    fields = ('title','company','location','salary','description','posted_date','closing_date','job_url','apply_url')
    old = conn.execute('SELECT '+','.join(fields)+' FROM jobs WHERE source=? AND job_id=?', (SOURCE, job['job_id'])).fetchone()
    item = dict(job)
    if old:
        for field, previous in zip(fields, old):
            if item[field] in ('', common.UNK) and previous and previous != common.UNK:
                item[field] = previous
    common.save_job(conn, item)
    return item

def record_closed(conn, slug, seen):
    conn.execute('CREATE TABLE IF NOT EXISTS connector_closed (source TEXT NOT NULL, job_id TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(source,job_id))')
    prefix = SOURCE + ':' + slug + ':'
    known = [r[0] for r in conn.execute('SELECT job_id FROM jobs WHERE source=?', (SOURCE,)) if r[0].startswith(prefix)]
    for job_id in known:
        if job_id in seen:
            conn.execute('DELETE FROM connector_closed WHERE source=? AND job_id=?', (SOURCE, job_id))
        else:
            conn.execute('INSERT OR REPLACE INTO connector_closed VALUES (?,?,?)', (SOURCE, job_id, 'absent from complete feed'))
    conn.commit()

def collect_company(slug, company, fetch_fn, conn, stats, limit=None, pages=None, demo=False):
    token = None
    tokens = set()
    seen = set()
    stats['feeds'][slug] = {'seen':seen, 'total':None, 'complete':False}
    page = 0
    while True:
        page += 1
        payload = {'query':'','location':[{'countryCode':'GB'}] if _UK_ONLY else [],'department':[],'worktype':[],'remote':[]}
        if token:
            payload['token'] = token
        url = 'https://apply.workable.com/api/v3/accounts/' + quote(slug, safe='') + '/jobs'
        rows, total, next_token = parse_list_page(fetch_fn(url, method='POST', data=payload), slug, company)
        feed = stats['feeds'][slug]
        if feed['total'] is not None and feed['total'] != total:
            print(f'WARNING: {slug}: stated total changed from {feed["total"]} to {total} while paging; no jobs will be closed for this feed.', flush=True)
            feed['shifted'] = True
        feed['total'] = total
        omitted = False
        page_new = 0
        for row in rows:
            if row['job_id'] in seen:
                continue
            if limit is not None and len(stats['rows']) >= limit:
                omitted = True
                break
            seen.add(row['job_id'])
            is_new = not conn or not common.is_known(conn, SOURCE, row['job_id'])
            if is_new:
                stats['new'].add(row['job_id'])
                page_new += 1
            row = save_row(conn, row) if conn else row
            stats['rows'][row['job_id']] = row
            code = row['job_id'].rsplit(':', 1)[-1]
            detail_url = 'https://apply.workable.com/api/v2/accounts/' + quote(slug, safe='') + '/jobs/' + quote(code, safe='')
            row = parse_job_page(fetch_fn(detail_url), row)
            row = save_row(conn, row) if conn else row
            stats['rows'][row['job_id']] = row
            if demo:
                print(json.dumps(row, ensure_ascii=False), flush=True)
        print(f'[{page}/{max(1, math.ceil(total/10))}] {slug} page {page}: {len(rows)} jobs, {page_new} new', flush=True)
        if omitted or (limit is not None and len(stats['rows']) >= limit and next_token):
            break
        if not next_token:
            feed['complete'] = len(seen) == total and not feed.get('shifted')
            break
        if not rows or next_token in tokens:
            raise ValueError('Workable paging token repeated or page was empty')
        tokens.add(next_token)
        if pages is not None and page >= pages:
            break
        token = next_token
    if feed['complete'] and conn:
        record_closed(conn, slug, seen)

def execute(employers, fetch_fn, conn, csv_path, limit=None, pages=None, demo=False):
    stats = {'rows':{}, 'new':set(), 'feeds':{}}
    code = 0
    try:
        for slug, company in employers.items():
            if limit is not None and len(stats['rows']) >= limit:
                break
            try: collect_company(slug, company, fetch_fn, conn, stats, limit, pages, demo)
            except ValueError as exc:  # one bad employer must not end the whole run
                print(f'ERROR ({slug}): {exc}; continuing with the next employer', flush=True); code = 1
    except Blocked as exc:
        print('BLOCKED: ' + str(exc), flush=True)
        code = 2
    except Exception as exc:
        print('ERROR: ' + str(exc), flush=True)
        code = 1
    finally:
        if conn:
            try:
                common.export_csv(conn, SOURCE, csv_path)
            except Exception as exc:
                print('ERROR writing CSV: ' + str(exc), flush=True)
                if code != 2:
                    code = 1
        for slug, feed in stats['feeds'].items():
            if feed['total'] is not None:
                n, total = len(feed['seen']), feed['total']
                print(f'{slug}: collected {n} of {total}', flush=True)
                if n != total:
                    print('WARNING: collected count differs from stated total; no jobs closed for this feed.', flush=True)
        descriptions = sum(r['description'] != common.UNK for r in stats['rows'].values())
        print(f"Summary: {len(stats['rows'])} jobs collected, {len(stats['new'])} new, {descriptions} with descriptions", flush=True)
    return code, stats

ALL_UK_URL = 'https://jobs.workable.com/api/v1/jobs?location=United+Kingdom&limit=20'  # the API refuses limit above 20

def fix_mojibake(text):
    # some employers' text arrives double-encoded (a pound sign shows as 'Â£'); undo it when it round-trips cleanly
    if 'Â' in text or 'â€' in text:
        try: return text.encode('cp1252').decode('utf-8')
        except (UnicodeEncodeError, UnicodeDecodeError): pass
    return text

def parse_all_uk_page(body):
    data = json.loads(body)
    if not isinstance(data, dict) or not isinstance(data.get('jobs'), list) or not isinstance(data.get('totalSize'), int):
        raise ValueError('Workable job board page is missing jobs or totalSize')
    rows = []
    for record in data['jobs']:
        uid = str(record.get('id') or '').strip()
        if not uid:
            raise ValueError('Workable job board record is missing id')
        places = []
        for loc in (record.get('locations') or []):
            if loc and loc != 'TELECOMMUTE' and loc not in places:
                places.append(str(loc))
        if record.get('workplace') == 'remote' and 'Remote' not in places:
            places.append('Remote')
        pieces = [plain_html(record.get(k) or '') for k in ('description', 'requirementsSection', 'benefitsSection')]
        url = str(record.get('url') or '').strip()
        rows.append({'job_id': f'workable:uk:{uid}', 'source': SOURCE, 'title': clean_text(record.get('title')),
                     'company': clean_text((record.get('company') or {}).get('title')), 'location': '; '.join(places) or common.UNK,
                     'salary': common.UNK, 'description': fix_mojibake('\n'.join(x for x in pieces if x)) or common.UNK,
                     'posted_date': iso(record.get('created')), 'closing_date': '', 'job_url': url or common.UNK,
                     'apply_url': url or common.UNK, 'raw_record': json.dumps(record, ensure_ascii=False)})
    return rows, data['totalSize'], data.get('nextPageToken')

RESUME_FILE = os.path.join(HERE, 'all_uk_resume.json')

def execute_all_uk(fetch_fn, conn, csv_path, limit=None, pages=None, resume=True):
    """Read Workable's own public job board (jobs.workable.com) for 'United Kingdom': every employer, 20 jobs a request,
    full description included, so there is no per-job detail request."""
    stats = {'rows': {}, 'new': set()}
    code, token, tokens, page, total = 0, None, set(), 0, None
    have_rows = conn.execute("SELECT 1 FROM jobs WHERE source=? AND job_id LIKE 'workable:uk:%' LIMIT 1", (SOURCE,)).fetchone()
    if resume and os.path.exists(RESUME_FILE) and have_rows:  # a stale token with an emptied database is ignored
        saved = json.load(open(RESUME_FILE, encoding='utf-8'))
        token, page = saved['token'], saved['page']
        print(f'Resuming after page {page} (saved by the last run). To start from page 1 instead, tick "Start again from page 1".', flush=True)
    try:
        while True:
            page += 1
            url = ALL_UK_URL + ('&pageToken=' + quote(token, safe='') if token else '')
            rows, total_now, next_token = parse_all_uk_page(fetch_fn(url))
            if total is not None and total != total_now:
                print(f'WARNING: the site total moved from {total} to {total_now} while paging (jobs are being posted); continuing.', flush=True)
            total = total_now
            of_pages = max(1, math.ceil(total / 20))
            for row in rows:
                if row['job_id'] in stats['rows']:
                    continue
                if limit is not None and len(stats['rows']) >= limit:
                    next_token = None
                    break
                is_new = not common.is_known(conn, SOURCE, row['job_id'])
                row = save_row(conn, row)
                stats['rows'][row['job_id']] = row
                if is_new: stats['new'].add(row['job_id'])
                print(f"[{page}/{of_pages}] job {len(stats['rows'])}: {'new' if is_new else 'refreshed'} | {row['title']} | {row['company']}", flush=True)
            if not next_token or not rows:
                if os.path.exists(RESUME_FILE) and not (limit is not None and len(stats['rows']) >= limit):
                    os.remove(RESUME_FILE)  # reached the end: nothing left to resume
                break
            if next_token in tokens:
                raise ValueError('Workable paging token repeated')
            tokens.add(next_token)
            with open(RESUME_FILE, 'w', encoding='utf-8') as f:
                json.dump({'token': next_token, 'page': page}, f)
            if pages is not None and page >= pages:
                break
            token = next_token
    except Blocked as exc:
        print('BLOCKED: ' + str(exc), flush=True); code = 2
    except Exception as exc:
        print('ERROR: ' + str(exc), flush=True); code = 1
    finally:
        try: common.export_csv(conn, SOURCE, csv_path)
        except Exception as exc:
            print('ERROR writing CSV: ' + str(exc), flush=True)
            if code != 2: code = 1
        if total is not None:
            print(f"Site says {total} UK jobs; collected {len(stats['rows'])} this run.", flush=True)
        print(f"Summary: {len(stats['rows'])} jobs collected, {len(stats['new'])} new", flush=True)
    return code, stats

def fake_feed(total=25):
    sample = json.loads(LIST_SAMPLE)
    records = []
    for i in range(25):
        item = dict(sample)
        item['shortcode'] = f'TEST{i:03d}'
        records.append(item)
    visited = []
    def fake(url, method='GET', data=None):
        if method == 'POST':
            token = (data or {}).get('token')
            visited.append(token)
            index = {None:0, 'one':1, 'two':2}[token]
            response = {'results':records[index*10:(index+1)*10], 'total':total}
            if index < 2:
                response['nextPage'] = ('one','two')[index]
            return json.dumps(response)
        return json.dumps({'shortcode':url.rsplit('/',1)[-1], 'description':'<p>Fixture description</p>', 'requirements':'', 'benefits':''})
    return fake, visited

def selftest():
    checks = 0
    def check(name, condition):
        nonlocal checks
        if not condition:
            raise AssertionError(name)
        checks += 1
        print('PASS ' + name, flush=True)
    try:
        body = json.dumps({'results':[json.loads(LIST_SAMPLE)],'total':1})
        row = parse_list_page(body, 'starling-bank', 'Starling Bank')[0][0]
        expected = {'job_id':'workable:starling-bank:A57043FDA8','title':'Junior Technical Project Manager - Engine by Starling','company':'Starling Bank','location':'London, United Kingdom','salary':'_unknown_','posted_date':'2026-11-03','closing_date':'','job_url':'https://apply.workable.com/starling-bank/j/A57043FDA8/'}
        check('list fixture expected fields', all(row[k] == v for k,v in expected.items()) and row['apply_url'] == expected['job_url'])
        messy = parse_list_page(json.dumps({'results':[json.loads(MESSY_SAMPLE)],'total':1}), 'starling-bank', 'Starling Bank')[0][0]
        check('messy five locations and date', messy['location'] == 'London, United Kingdom; Manchester, United Kingdom; Cardiff, United Kingdom; Southampton, United Kingdom; Dublin, Ireland' and messy['posted_date'] == '2026-11-02')
        detail = parse_job_page(DETAIL_SAMPLE, row)
        expected_detail = 'At Engine by Starling, we are on a mission to find and work with leading banks all around the world who have the ambition to build rapid growth businesses, on our technology.\nEngine is ...\nIdeally you will have:\nEnd-to-end Project or Programme Management experience, ideally within a technology or financial services environment.\nProven experience wo...\n33 days holiday (including public holidays, which you can take when it works best for you)\nAn extra day’s holiday for your birthday\nAnnual leave is increased with length of ser...'
        check('detail fixture paragraphs and list breaks', detail['description'] == expected_detail and detail['raw_record'] == row['raw_record'])
        modified = json.loads(LIST_SAMPLE); modified.update({'locations':[{'city':'London','country':'United Kingdom'},{'city':'London','country':'United Kingdom'}], 'remote':True, 'title':'', 'published':'bad'})
        edge = parse_list_page(json.dumps({'results':[modified],'total':1}), 'starling-bank', '')[0][0]
        check('empty field, duplicate place, remote and invalid date', edge['title'] == common.UNK and edge['company'] == 'starling-bank' and edge['location'] == 'London, United Kingdom; Remote' and edge['posted_date'] == '')
        modified.update({'locations':[], 'location':{}, 'remote':False})
        check('missing location becomes unknown', parse_list_page(json.dumps({'results':[modified],'total':1}), 's', '')[0][0]['location'] == common.UNK)
        def contract(r):
            return set(r) == KEYS and all(v is not None for v in r.values()) and r['source'] == SOURCE and r['job_id'].startswith('workable:') and all(not r[k] or iso(r[k]) == r[k] for k in ('posted_date','closing_date')) and isinstance(json.loads(r['raw_record']), dict) and all(r[k] != '' for k in ('title','company','location','salary','description','job_url','apply_url'))
        check('12-key contract for all fixtures', all(contract(r) for r in (row,messy,detail,edge)))
        fake, visits = fake_feed(); capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            status, stats = execute({'starling-bank':'Starling Bank'}, fake, None, None)
        check('token paging 10 + 10 + 5', status == 0 and len(stats['rows']) == 25 and visits == [None,'one','two'] and 'WARNING' not in capture.getvalue() and all(contract(r) for r in stats['rows'].values()))
        fake, visits = fake_feed(30); capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            status, stats = execute({'starling-bank':'Starling Bank'}, fake, None, None)
        check('mismatched total warns', status == 0 and len(stats['rows']) == 25 and 'WARNING' in capture.getvalue() and not stats['feeds']['starling-bank']['complete'])
        with tempfile.TemporaryDirectory() as tmp:
            conn = common.init_db(os.path.join(tmp,'test.sqlite')); path = os.path.join(tmp,'test.csv')
            save_row(conn, detail); save_row(conn, row)
            stored = conn.execute('SELECT description FROM jobs WHERE source=? AND job_id=?', (SOURCE,row['job_id'])).fetchone()[0]
            check('upsert and description preservation', conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0] == 1 and stored == detail['description'])
            common.export_csv(conn, SOURCE, path)
            with open(path, encoding='utf-8-sig', newline='') as f:
                reader = csv.DictReader(f); columns = reader.fieldnames; exported = list(reader)
            check('CSV columns and row count', columns == list(common.CSV_COLUMNS) and len(exported) == 1)
            other = dict(row); other['job_id'] = 'workable:starling-bank:OLD'; save_row(conn,other)
            record_closed(conn,'starling-bank',{row['job_id']})
            check('complete-feed closure status', [entry[0] for entry in conn.execute('SELECT job_id FROM connector_closed').fetchall()] == [other['job_id']])
            fake,unused = fake_feed()
            with contextlib.redirect_stdout(io.StringIO()): partial,unused = execute({'starling-bank':'Starling Bank'},fake,conn,path,limit=1)
            check('limited feed closes no jobs',partial == 0 and [r[0] for r in conn.execute('SELECT job_id FROM connector_closed')] == [other['job_id']])
            if os.path.exists(path): os.remove(path)
            calls = []
            def blocked(url, method='GET', data=None):
                calls.append(url); raise Blocked('HTTP 403; stopping without retry')
            with contextlib.redirect_stdout(io.StringIO()):
                status, unused = execute({'starling-bank':'Starling Bank'}, blocked, conn, path)
            check('403 exits 2, no retry, CSV retained', status == 2 and len(calls) == 1 and os.path.isfile(path) and conn.execute('SELECT COUNT(*) FROM connector_closed').fetchone()[0] == 1)
            conn.close()
        calls = []
        def fake_open(req, timeout):
            calls.append((req,timeout)); raise HTTPError(req.full_url,403,'blocked',{},None)
        global _LAST
        _LAST = None
        with patch(__name__ + '.urlopen', fake_open):
            try: fetch('https://apply.workable.com/api/v3/accounts/x/jobs', 'POST', {})
            except Blocked: pass
            else: raise AssertionError('403 was not blocked')
        check('honest User-Agent, timeout and no retry', len(calls) == 1 and calls[0][0].get_header('User-agent') == UA and calls[0][1] == 30)
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self): return b'<title>Just a moment</title>'
        calls = []; _LAST = None
        def verify(req, timeout): calls.append(req); return Response()
        with patch(__name__ + '.urlopen', verify):
            with contextlib.redirect_stdout(io.StringIO()):
                status, unused = execute({'x':'x'}, fetch, None, None)
        check('verification page exits 2 without retry', status == 2 and len(calls) == 1)
        def not_found(req, timeout): raise HTTPError(req.full_url, 404, 'not found', {}, None)
        _LAST = None
        with patch(__name__+'.urlopen', not_found):
            no_jobs, no_total, no_token = parse_list_page(fetch('https://apply.workable.com/api/v3/accounts/no-such-slug/jobs','POST',{}),'no-such-slug','')
        check('unknown employer 404 is an empty feed', no_jobs == [] and no_total == 0 and not no_token)
        blocked_statuses_ok = True
        for status_code in (403, 429, 503):
            attempts = []
            def blocked_open(req, timeout, status_code=status_code):
                attempts.append(req)
                raise HTTPError(req.full_url, status_code, 'blocked', {}, None)
            _LAST = None
            with patch(__name__+'.urlopen', blocked_open):
                try: fetch('https://apply.workable.com/api/v3/accounts/x/jobs', 'POST', {})
                except Blocked: pass
                else: blocked_statuses_ok = False
            blocked_statuses_ok = blocked_statuses_ok and len(attempts) == 1
        check('403, 429 and 503 never retry', blocked_statuses_ok)
        check('redirects and environment proxies are disabled', not _NO_PROXY.proxies and NoRedirect().redirect_request(None,None,302,'',{},'https://example.invalid/') is None)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try: main(['--delay','0','--selftest'])
            except SystemExit as exc: delay_status = exc.code
            else: delay_status = None
        check('below-minimum delay is an error with exit 1', delay_status == 1)
        fake_page = json.dumps({'totalSize': 41, 'nextPageToken': 'abc', 'jobs': [{'id': 'u1', 'title': 'Analyst', 'description': '<p>Pay Â£14.10</p>',
                                'locations': ['Leeds, England, United Kingdom'], 'created': '2026-11-06T15:10:13.534Z', 'url': 'https://jobs.workable.com/view/x/y',
                                'company': {'title': 'Acme'}, 'workplace': 'remote'}]})
        r, t, n = parse_all_uk_page(fake_page)
        check('all-UK page parses to a row with fixed pound sign and next token', t == 41 and n == 'abc' and r[0]['job_id'] == 'workable:uk:u1' and r[0]['company'] == 'Acme'
              and r[0]['posted_date'] == '2026-11-06' and '£14.10' in r[0]['description'] and r[0]['location'] == 'Leeds, England, United Kingdom; Remote')
        print(f'SELFTEST PASSED ({checks} checks)', flush=True)
        return 0
    except Exception as exc:
        print('SELFTEST FAILED: ' + str(exc), flush=True)
        return 1

def positive_int(value):
    n = int(value)
    if n < 1: raise argparse.ArgumentTypeError('must be at least 1')
    return n

def main(argv=None):
    global _DELAY, _UK_ONLY
    p = CLIParser(description='Collect a complete Workable employer feed.')
    p.add_argument('--slug', help='Workable employer slug (default starling-bank)')
    p.add_argument('--companies-file', help='UTF-8 JSON object mapping slugs to display names')
    p.add_argument('--limit', type=positive_int); p.add_argument('--pages', type=positive_int)
    p.add_argument('--delay', type=float, default=MIN_DELAY)
    p.add_argument('--uk-only', action='store_true', help='keep only jobs located in the United Kingdom')
    p.add_argument('--all-uk', action='store_true', help="read Workable's public job board for United Kingdom (all employers, ~10,000 jobs, descriptions included)")
    p.add_argument('--restart', action='store_true', help='with --all-uk: ignore the saved position and start from page 1')
    p.add_argument('--demo', action='store_true'); p.add_argument('--selftest', action='store_true')
    args = p.parse_args(argv)
    if not math.isfinite(args.delay) or args.delay < MIN_DELAY: p.error('delay must be at least 0.5 seconds')
    _DELAY = args.delay; _UK_ONLY = args.uk_only
    if args.selftest: return selftest()
    if args.demo:
        print('DEMO: fixture data only; no internet requests or database writes.', flush=True)
        fake, unused = fake_feed()
        return execute({'starling-bank':'Starling Bank'}, fake, None, None, limit=args.limit or 1, pages=args.pages, demo=True)[0]
    if args.all_uk:
        if args.delay == MIN_DELAY: _DELAY = 2.0  # 1 request a second was refused with HTTP 429 at page 313 on 6 Nov
        conn = common.init_db(DB_FILE)
        try: return execute_all_uk(fetch, conn, CSV_FILE, args.limit, args.pages, resume=not args.restart)[0]
        finally: conn.close()
    try:
        employers = {'starling-bank':'Starling Bank'}
        if args.companies_file:
            with open(args.companies_file, encoding='utf-8-sig') as f: employers = json.load(f)
            if not isinstance(employers, dict) or not all(isinstance(k,str) and k.strip() and (isinstance(v,str) or v is None) for k,v in employers.items()):
                raise ValueError('companies file must be a JSON object of slug: display name')
        if args.slug: employers = {args.slug: employers.get(args.slug) or args.slug}
        if not employers: raise ValueError('no employer slugs supplied')
        conn = common.init_db(DB_FILE)
        try: return execute(employers, fetch, conn, CSV_FILE, args.limit, args.pages)[0]
        finally: conn.close()
    except Exception as exc:
        print('ERROR: ' + str(exc), flush=True)
        return 1

if __name__ == '__main__':
    sys.exit(main())
