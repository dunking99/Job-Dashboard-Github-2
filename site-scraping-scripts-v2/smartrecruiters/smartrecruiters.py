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
from decimal import Decimal, InvalidOperation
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

SOURCE = 'smartrecruiters'
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, 'smartrecruiters.sqlite')
CSV_FILE = os.path.join(HERE, 'smartrecruiters_jobs.csv')
UA = 'PersonalJobFinder/1.0 (personal use)'
MIN_DELAY = 0.5
_DELAY = MIN_DELAY
_UK_ONLY = False  # set by --uk-only: ask the API for country=gb only
_LAST = None
KEYS = {'job_id','source','title','company','location','salary','description','posted_date','closing_date','job_url','apply_url','raw_record'}
LIST_SAMPLE = r'''{"id":"744000159404203","name":"Senior Staff Software Engineer","uuid":"f18e99d1-6768-4074-9e23-d09741ccd1b6","jobAdId":"e6860489-9e0c-4628-ab7d-7ad69840c2fe","defaultJobAd":true,"refNumber":"R9946","company":{"identifier":"Wise","name":"Wise"},"releasedDate":"2026-11-03T14:52:33.620Z","location":{"city":"Budapest","country":"hu","address":"Váci út, 80","postalCode":"1133","remote":false,"hybrid":true,"hybridDescription":"We are visiting the office twice per a week.","fullLocation":"Budapest, , Hungary"},"industry":{"id":"financial_services","label":"Financial Services"},"department":{},"function":{"id":"engineering","label":"Engineering"},"typeOfEmployment":{"id":"permanent","label":"Full-time"},"experienceLevel":{"id":"mid_senior_level","label":"Mid-Senior Level"}}'''
DETAIL_SAMPLE = '''{"id":"744000159404203","applyUrl":"https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true","postingUrl":"https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer","compensation":{"min":2700000,"max":3750000,"currency":"HUF","period":"MONTHLY"},"jobAd":{"sections":{"jobDescription":{"text":"<p><strong>The team you’ll be working with: Mitigation Platform Squad</strong></p><p>At Wise, we’re on a mission to make financial services faster, si..."}}}}'''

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

def text(value):
    return str(value).strip() if value is not None and str(value).strip() else common.UNK

def iso(value):
    try: return dt.date.fromisoformat(str(value)[:10]).isoformat()
    except (TypeError, ValueError): return ''

def plain_html(value):
    soup = BeautifulSoup(value or '', 'html.parser')
    for tag in soup(['script','style']): tag.decompose()
    for tag in soup.find_all(['p','li','br','div','h1','h2','h3']):
        tag.insert_before('\n')
        if tag.name != 'br': tag.insert_after('\n')
    return '\n'.join(x for x in (re.sub(r'\s+',' ',line).strip() for line in soup.get_text().splitlines()) if x)

def parse_list_page(body, company_id):
    data = json.loads(body)
    if not isinstance(data,dict) or not isinstance(data.get('content'),list) or not isinstance(data.get('totalFound'),int):
        raise ValueError('SmartRecruiters list is missing content or totalFound')
    rows = []
    for record in data['content']:
        job_id = str(record.get('id') or '').strip()
        if not job_id: raise ValueError('SmartRecruiters record has no id')
        loc = record.get('location') or {}
        if not isinstance(loc,dict): raise ValueError('SmartRecruiters location is not an object')
        full = ', '.join(x.strip() for x in str(loc.get('fullLocation') or '').split(',') if x.strip()) or common.UNK
        if loc.get('remote') is True: full += '; Remote'
        org = record.get('company') or {}
        if not isinstance(org,dict): raise ValueError('SmartRecruiters company is not an object')
        rows.append({'job_id':f'smartrecruiters:{company_id}:{job_id}','source':SOURCE,'title':text(record.get('name')),
                     'company':text(org.get('name')),'location':full,'salary':common.UNK,'description':common.UNK,
                     'posted_date':iso(record.get('releasedDate')),'closing_date':'','job_url':common.UNK,'apply_url':common.UNK,
                     'raw_record':json.dumps(record,ensure_ascii=False)})
    return rows, data['totalFound']

def compensation_text(value):
    if not value: return common.UNK
    if not isinstance(value,dict): return common.UNK
    try:
        low, high = Decimal(str(value['min'])), Decimal(str(value['max']))
        currency = str(value['currency']).strip()
        period = {'MONTHLY':'month','YEARLY':'year','HOURLY':'hour'}[value['period']]
        if not currency or not low.is_finite() or not high.is_finite(): raise ValueError('invalid compensation')
        return f'{currency} {low:,} - {high:,} per {period}'
    except (KeyError, InvalidOperation, ValueError) as exc:
        return common.UNK  # partial pay (no period / no max): keep the job, leave the salary unknown

def parse_job_page(body, base_job):
    data = json.loads(body)
    if not isinstance(data,dict): raise ValueError('SmartRecruiters detail is not an object')
    if data.get('id') and str(data['id']) != base_job['job_id'].rsplit(':',1)[-1]:
        raise ValueError('SmartRecruiters detail id does not match list')
    job = dict(base_job)
    job['salary'] = compensation_text(data.get('compensation'))
    job['job_url'] = text(data.get('postingUrl'))
    job['apply_url'] = text(data.get('applyUrl'))
    sections = (data.get('jobAd') or {}).get('sections') or {}
    if not isinstance(sections,dict): raise ValueError('SmartRecruiters jobAd.sections is not an object')
    pieces = [plain_html((sections.get(k) or {}).get('text') or '') for k in ('companyDescription','jobDescription','qualifications','additionalInformation')]
    job['description'] = '\n'.join(x for x in pieces if x) or common.UNK
    return job

def fetch(url, method='GET', data=None):
    global _LAST
    parsed = parse_url(url)
    if parsed.scheme != 'https' or parsed.hostname != 'api.smartrecruiters.com': raise ValueError('URL is outside the documented smartrecruiters host')
    if not parsed.path.startswith('/v1/companies/'): raise ValueError('URL is outside documented SmartRecruiters API paths')
    if method != 'GET' or data is not None: raise ValueError('SmartRecruiters uses GET only')
    if _LAST is not None:
        wait = _DELAY - (time.monotonic() - _LAST)
        if wait > 0: time.sleep(wait)
    req = Request(url, headers={'User-Agent':UA}, method='GET')
    _LAST = time.monotonic()
    try:
        with urlopen(req, timeout=30) as response: body = response.read().decode('utf-8',errors='replace')
    except HTTPError as exc:
        if exc.code in (403,429,503): raise Blocked(f'HTTP {exc.code}; stopping without retry') from exc
        if 300 <= exc.code < 400: raise ValueError(f'HTTP {exc.code} redirect not followed; destination not documented') from exc
        raise
    if re.search(r'(?is)<title[^>]*>\s*(?:just a moment|verification|verify|access denied)|<h[12][^>]*>\s*(?:just a moment|verification required|verify (?:that )?you|access denied)|verify (?:that )?you are human|checking your browser',body):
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

def record_closed(conn, company_id, seen):
    conn.execute('CREATE TABLE IF NOT EXISTS connector_closed (source TEXT NOT NULL, job_id TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(source,job_id))')
    prefix = SOURCE + ':' + company_id + ':'
    known = [r[0] for r in conn.execute('SELECT job_id FROM jobs WHERE source=?',(SOURCE,)) if r[0].startswith(prefix)]
    for job_id in known:
        if job_id in seen: conn.execute('DELETE FROM connector_closed WHERE source=? AND job_id=?',(SOURCE,job_id))
        else: conn.execute('INSERT OR REPLACE INTO connector_closed VALUES (?,?,?)',(SOURCE,job_id,'absent from complete feed'))
    conn.commit()

def collect_company(company_id, fetch_fn, conn, stats, limit=None, pages=None, demo=False):
    seen = set(); page = 0; offset = 0
    stats['feeds'][company_id] = {'seen':seen,'total':None,'complete':False}
    while True:
        page += 1
        url = 'https://api.smartrecruiters.com/v1/companies/' + quote(company_id,safe='') + f'/postings?limit=100&offset={offset}' + ('&country=gb' if _UK_ONLY else '')
        rows,total = parse_list_page(fetch_fn(url),company_id)
        feed = stats['feeds'][company_id]
        if feed['total'] is not None and feed['total'] != total:
            print(f'WARNING: {company_id}: stated total changed from {feed["total"]} to {total} while paging; no jobs will be closed for this feed.',flush=True)
            feed['shifted'] = True
        feed['total'] = total
        omitted = False; page_new = 0
        for row in rows:
            if row['job_id'] in seen: continue
            if limit is not None and len(stats['rows']) >= limit:
                omitted = True; break
            seen.add(row['job_id'])
            if not conn or not common.is_known(conn,SOURCE,row['job_id']):
                stats['new'].add(row['job_id']); page_new += 1
            row = save_row(conn,row) if conn else row
            stats['rows'][row['job_id']] = row
            posting_id = row['job_id'].rsplit(':',1)[-1]
            detail_url = 'https://api.smartrecruiters.com/v1/companies/' + quote(company_id,safe='') + '/postings/' + quote(posting_id,safe='')
            row = parse_job_page(fetch_fn(detail_url),row)
            row = save_row(conn,row) if conn else row
            stats['rows'][row['job_id']] = row
            if demo: print(json.dumps(row,ensure_ascii=False),flush=True)
        print(f'[{page}/{max(1,math.ceil(total/100))}] {company_id} page {page}: {len(rows)} jobs, {page_new} new',flush=True)
        offset += 100
        if omitted or (limit is not None and len(stats['rows']) >= limit and offset < total): break
        if not rows or offset >= total:
            feed['complete'] = len(seen) == total and not feed.get('shifted')
            break
        if pages is not None and page >= pages: break
    if feed['complete'] and conn: record_closed(conn,company_id,seen)

def execute(companies, fetch_fn, conn, csv_path, limit=None, pages=None, demo=False):
    stats = {'rows':{},'new':set(),'feeds':{}}; code = 0
    try:
        for company_id in companies:
            if limit is not None and len(stats['rows']) >= limit: break
            try: collect_company(company_id,fetch_fn,conn,stats,limit,pages,demo)
            except ValueError as exc:  # one bad employer must not end the whole run
                print(f'ERROR ({company_id}): {exc}; continuing with the next employer',flush=True); code = 1
    except Blocked as exc:
        print('BLOCKED: '+str(exc),flush=True); code = 2
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True); code = 1
    finally:
        if conn:
            try: common.export_csv(conn,SOURCE,csv_path)
            except Exception as exc:
                print('ERROR writing CSV: '+str(exc),flush=True)
                if code != 2: code = 1
        for company_id,feed in stats['feeds'].items():
            if feed['total'] is not None:
                n,total = len(feed['seen']),feed['total']
                print(f'{company_id}: collected {n} of {total}',flush=True)
                if n != total: print('WARNING: collected count differs from stated total; no jobs closed for this feed.',flush=True)
        descriptions = sum(r['description'] != common.UNK for r in stats['rows'].values())
        print(f"Summary: {len(stats['rows'])} jobs collected, {len(stats['new'])} new, {descriptions} with descriptions",flush=True)
    return code,stats

def fake_feed(total=250):
    sample = json.loads(LIST_SAMPLE); records = []
    for i in range(250):
        item = dict(sample); item['id'] = f'TEST{i:03d}'; records.append(item)
    visits = []
    def fake(url,method='GET',data=None):
        if '?limit=100&offset=' in url:
            offset = int(url.rsplit('=',1)[1]); visits.append(offset)
            return json.dumps({'offset':offset,'limit':100,'totalFound':total,'content':records[offset:offset+100]})
        return json.dumps({'id':url.rsplit('/',1)[-1],'jobAd':{'sections':{'jobDescription':{'text':'<p>Fixture description</p>'}}}})
    return fake,visits

def selftest():
    checks = 0
    def check(name,condition):
        nonlocal checks
        if not condition: raise AssertionError(name)
        checks += 1; print('PASS '+name,flush=True)
    try:
        row = parse_list_page(json.dumps({'content':[json.loads(LIST_SAMPLE)],'totalFound':1}), 'Wise')[0][0]
        detail = parse_job_page(DETAIL_SAMPLE,row)
        expected = {'job_id':'smartrecruiters:Wise:744000159404203','title':'Senior Staff Software Engineer','company':'Wise','location':'Budapest, Hungary','salary':'HUF 2,700,000 - 3,750,000 per month','posted_date':'2026-11-03','closing_date':'','job_url':'https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer','apply_url':'https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true'}
        check('list and detail fixture expected fields', all(detail[k] == v for k,v in expected.items()))
        check('detail HTML paragraphs and list record retained', detail['description'] == 'The team you’ll be working with: Mitigation Platform Squad\nAt Wise, we’re on a mission to make financial services faster, si...' and detail['raw_record'] == row['raw_record'])
        item = json.loads(LIST_SAMPLE); item['location']['fullLocation'] = 'London, , United Kingdom'
        london = parse_list_page(json.dumps({'content':[item],'totalFound':1}),'Wise')[0][0]
        check('empty location parts removed', london['location'] == 'London, United Kingdom')
        del item['location']['fullLocation']; item['name'] = ''; item['company'] = {}; item['releasedDate'] = 'bad'
        missing = parse_list_page(json.dumps({'content':[item],'totalFound':1}),'Wise')[0][0]
        check('missing location and fields', missing['location'] == '_unknown_' and missing['title'] == common.UNK and missing['company'] == common.UNK and missing['posted_date'] == '')
        no_pay = parse_job_page('{}',row)
        check('missing compensation and URLs', no_pay['salary'] == '_unknown_' and no_pay['job_url'] == common.UNK and no_pay['apply_url'] == common.UNK)
        check('yearly compensation fixture', compensation_text({'min':30000,'max':35000,'currency':'GBP','period':'YEARLY'}) == 'GBP 30,000 - 35,000 per year')
        item['location'] = {'fullLocation':'London, , United Kingdom','remote':True}
        check('remote is a separate place', parse_list_page(json.dumps({'content':[item],'totalFound':1}),'Wise')[0][0]['location'] == 'London, United Kingdom; Remote')
        check('unknown compensation period keeps the job, salary unknown', compensation_text({'min':1,'max':2,'currency':'GBP','period':'WEEKLY'}) == common.UNK)
        def contract(r):
            return set(r) == KEYS and all(v is not None for v in r.values()) and r['source'] == SOURCE and r['job_id'].startswith('smartrecruiters:') and all(not r[k] or iso(r[k]) == r[k] for k in ('posted_date','closing_date')) and isinstance(json.loads(r['raw_record']),dict) and all(r[k] != '' for k in ('title','company','location','salary','description','job_url','apply_url'))
        check('12-key contract for all fixtures', all(contract(r) for r in (row,detail,london,missing,no_pay)))
        fake,visits = fake_feed(); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute(['Wise'],fake,None,None)
        check('offset paging 100 + 100 + 50', status == 0 and len(stats['rows']) == 250 and visits == [0,100,200] and 'WARNING' not in capture.getvalue() and all(contract(r) for r in stats['rows'].values()))
        fake,visits = fake_feed(260); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute(['Wise'],fake,None,None)
        check('mismatched total warns', status == 0 and len(stats['rows']) == 250 and 'WARNING' in capture.getvalue() and not stats['feeds']['Wise']['complete'])
        with tempfile.TemporaryDirectory() as tmp:
            conn = common.init_db(os.path.join(tmp,'test.sqlite')); path = os.path.join(tmp,'test.csv')
            save_row(conn,detail); save_row(conn,row)
            stored = conn.execute('SELECT description FROM jobs WHERE source=? AND job_id=?',(SOURCE,row['job_id'])).fetchone()[0]
            check('upsert and description preservation', conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0] == 1 and stored == detail['description'])
            common.export_csv(conn,SOURCE,path)
            with open(path,encoding='utf-8-sig',newline='') as f:
                reader = csv.DictReader(f); cols = reader.fieldnames; exported = list(reader)
            check('CSV columns and row count', cols == list(common.CSV_COLUMNS) and len(exported) == 1)
            other = dict(row); other['job_id'] = 'smartrecruiters:Wise:OLD'; save_row(conn,other)
            record_closed(conn,'Wise',{row['job_id']})
            check('complete-feed closure status', [entry[0] for entry in conn.execute('SELECT job_id FROM connector_closed').fetchall()] == [other['job_id']])
            fake,unused = fake_feed()
            with contextlib.redirect_stdout(io.StringIO()): partial,unused = execute(['Wise'],fake,conn,path,limit=1)
            check('limited feed closes no jobs',partial == 0 and [r[0] for r in conn.execute('SELECT job_id FROM connector_closed')] == [other['job_id']])
            if os.path.exists(path): os.remove(path)
            calls = []
            def blocked(url,method='GET',data=None): calls.append(url); raise Blocked('HTTP 403; stopping without retry')
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute(['Wise'],blocked,conn,path)
            check('403 exits 2, no retry, CSV retained', status == 2 and len(calls) == 1 and os.path.isfile(path) and conn.execute('SELECT COUNT(*) FROM connector_closed').fetchone()[0] == 1)
            conn.close()
        calls = []
        def fake_open(req,timeout): calls.append((req,timeout)); raise HTTPError(req.full_url,403,'blocked',{},None)
        global _LAST
        _LAST = None
        with patch(__name__+'.urlopen',fake_open):
            try: fetch('https://api.smartrecruiters.com/v1/companies/Wise/postings')
            except Blocked: pass
            else: raise AssertionError('403 was not blocked')
        check('honest User-Agent, timeout and no retry', len(calls) == 1 and calls[0][0].get_header('User-agent') == UA and calls[0][1] == 30)
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self): return b'<title>Just a moment</title>'
        calls = []; _LAST = None
        def verify(req,timeout): calls.append(req); return Response()
        with patch(__name__+'.urlopen',verify):
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute(['Wise'],fetch,None,None)
        check('verification page exits 2 without retry', status == 2 and len(calls) == 1)
        blocked_statuses_ok = True
        for status_code in (403, 429, 503):
            attempts = []
            def blocked_open(req, timeout, status_code=status_code):
                attempts.append(req)
                raise HTTPError(req.full_url, status_code, 'blocked', {}, None)
            _LAST = None
            with patch(__name__+'.urlopen', blocked_open):
                try: fetch('https://api.smartrecruiters.com/v1/companies/Wise/postings')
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
        print(f'SELFTEST PASSED ({checks} checks)',flush=True); return 0
    except Exception as exc:
        print('SELFTEST FAILED: '+str(exc),flush=True); return 1

def positive_int(value):
    n = int(value)
    if n < 1: raise argparse.ArgumentTypeError('must be at least 1')
    return n

def main(argv=None):
    global _DELAY, _UK_ONLY
    p = CLIParser(description='Collect a complete SmartRecruiters company feed.')
    p.add_argument('--company',help='Case-sensitive company identifier (default Wise)')
    p.add_argument('--companies-file',help='UTF-8 JSON array of company identifiers, or object keyed by identifier')
    p.add_argument('--limit',type=positive_int); p.add_argument('--pages',type=positive_int)
    p.add_argument('--delay',type=float,default=MIN_DELAY)
    p.add_argument('--uk-only',action='store_true',help='keep only jobs located in the United Kingdom')
    p.add_argument('--demo',action='store_true'); p.add_argument('--selftest',action='store_true')
    args = p.parse_args(argv)
    if not math.isfinite(args.delay) or args.delay < MIN_DELAY: p.error('delay must be at least 0.5 seconds')
    _DELAY = args.delay; _UK_ONLY = args.uk_only
    if args.selftest: return selftest()
    if args.demo:
        print('DEMO: fixture data only; no internet requests or database writes.', flush=True)
        fake,unused = fake_feed()
        return execute(['Wise'],fake,None,None,limit=args.limit or 1,pages=args.pages,demo=True)[0]
    try:
        companies = ['Wise']
        if args.companies_file:
            with open(args.companies_file,encoding='utf-8-sig') as f: data = json.load(f)
            companies = list(data) if isinstance(data,(dict,list)) else []
            if not companies or not all(isinstance(x,str) and x.strip() for x in companies): raise ValueError('companies file must contain a JSON array or object of company identifiers')
        if args.company: companies = [args.company]
        conn = common.init_db(DB_FILE)
        try: return execute(companies,fetch,conn,CSV_FILE,args.limit,args.pages)[0]
        finally: conn.close()
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True); return 1

if __name__ == '__main__':
    sys.exit(main())
