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
from urllib.parse import urljoin
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from unittest.mock import patch
try:
    from bs4 import BeautifulSoup
except ModuleNotFoundError:
    print('ERROR: install beautifulsoup4 with: python -m pip install beautifulsoup4', file=sys.stderr, flush=True)
    sys.exit(1)

SOURCE = 'myjobscotland'
BASE = 'https://myjobscotland.gov.uk'
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE,'myjobscotland.sqlite')
CSV_FILE = os.path.join(HERE,'myjobscotland_jobs.csv')
UA = 'PersonalJobFinder/1.0 (personal use)'
MIN_DELAY = 1.0
_DELAY = MIN_DELAY
_LAST = None
KEYS = {'job_id','source','title','company','location','salary','description','posted_date','closing_date','job_url','apply_url','raw_record'}
CARD_SAMPLE = '''<div class="mjs-card__body">
 <div title="27/10/2026 - 10/11/2026" data-source="cornerstone" class="mjs-card__tag mjs-card__tags">...Promoted...</div>
 <h3 class="mjs-card__title mjs-card__title--medium no-margin"><a href="https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353">Registered Manager (Permanent)(Full Time)</a></h3>
 <span class="label">Published by Renfrewshire Council</span>
 <div class="mjs-card__description"><p>Mile End Centre, Paisley</p></div>
 <div class="mjs-card__tags"><span class="mjs-tag mjs-tag__secondary">Full Time</span><span class="mjs-tag mjs-tag__secondary">Permanent</span><span class="mjs-tag mjs-tag__secondary">£51,647.00 - £54,786.00</span><span class="mjs-tag mjs-tag__secondary">Closing on 10/11/2026</span></div>
</div>
<a href="/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628" class="js-apply ..." data-job-id="494353">Apply</a>
<span data-date="2026-10-27T00:00:00" class="job-date-added label" title="27/10/2026">Added 1 week ago</span>'''
DETAIL_SAMPLE = '''<script type="application/ld+json">{"@type":"JobPosting","title":"Registered Manager (Permanent)(Full Time)","datePosted":"2026-10-27T00:00:00","validThrough":"2026-11-10T23:59:59","employmentType":["FULL_TIME"],"baseSalary":{"value":{"minValue":"51647.00","maxValue":"54786.00","unitText":"YEAR"}},"hiringOrganization":{"name":"Renfrewshire Council"},"jobLocation":{"address":{"addressCountry":"GB"}},"description":"<p>Advert  Registered Manager - Telecare &amp; Community Alarms</p><p>Previous applicants need not apply.</p>"}</script>'''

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

class Blocked(Exception): pass

def text(value): return str(value).strip() if value is not None and str(value).strip() else common.UNK

def iso(value):
    try: return dt.date.fromisoformat(str(value)[:10]).isoformat()
    except (TypeError,ValueError): return ''

def uk_date(value):
    try: return dt.datetime.strptime(value.strip(),'%d/%m/%Y').date().isoformat()
    except (TypeError,ValueError,AttributeError): return ''

def plain_html(value):
    soup = BeautifulSoup(value or '','html.parser')
    for tag in soup(['script','style']): tag.decompose()
    for tag in soup.find_all(['p','li','br','div','h1','h2','h3']):
        tag.insert_before('\n')
        if tag.name != 'br': tag.insert_after('\n')
    return '\n'.join(x for x in (re.sub(r'\s+',' ',line).strip() for line in soup.get_text().splitlines()) if x)

def salary_pair(lo,hi,unit='YEAR'):
    try:
        low = float(str(lo).replace(',','')) if lo not in (None,'') else None
        high = float(str(hi).replace(',','')) if hi not in (None,'') else None
        if low is None and high is None: return common.UNK
        value = common.money(low, None if low is not None and low == high else high) or common.UNK
        suffix = {'YEAR':'','HOUR':' per hour','DAY':' per day','MONTH':' per month','WEEK':' per week'}.get(str(unit).upper())
        if suffix is None: raise ValueError('Unknown salary period: '+str(unit))
        return value + suffix
    except (TypeError,ValueError) as exc:
        raise ValueError('Invalid salary or salary period') from exc

def salary_card(value):
    match = re.search(r'£\s*([\d,]+(?:\.\d+)?)\s*(?:(?:-|–|to)\s*£?\s*([\d,]+(?:\.\d+)?))?',value,re.I)
    if not match: return common.UNK
    period = re.search(r'\bper\s+(hour|day|month|week|year)\b',value,re.I)
    return salary_pair(match.group(1),match.group(2),period.group(1).upper() if period else 'YEAR')

def jsonld_job(html):
    soup = BeautifulSoup(html,'html.parser')
    candidates = []
    for script in soup.find_all('script',attrs={'type':'application/ld+json'}):
        try: data = json.loads(script.string or script.get_text())
        except json.JSONDecodeError as exc: raise ValueError('Invalid JobPosting JSON-LD') from exc
        if isinstance(data,list): candidates.extend(data)
        elif isinstance(data,dict):
            candidates.append(data); candidates.extend(data.get('@graph',[]) if isinstance(data.get('@graph'),list) else [])
    for item in candidates:
        if isinstance(item,dict) and (item.get('@type') == 'JobPosting' or isinstance(item.get('@type'),list) and 'JobPosting' in item['@type']): return item
    raise ValueError('Job page has no JobPosting JSON-LD')

def parse_list_page(html):
    soup = BeautifulSoup(html,'html.parser'); rows = []
    for card in soup.select('.mjs-card__body'):
        link = card.select_one('.mjs-card__title a[href]')
        if not link: raise ValueError('myjobscotland card has no job link')
        url = urljoin(BASE,link['href'])
        match = re.search(r'-(\d+)(?:/)?$',url)
        if not match: raise ValueError('myjobscotland job link has no numeric id')
        number = match.group(1)
        apply = soup.find('a',attrs={'data-job-id':number})
        href = apply.get('href','') if apply else ''
        company = common.UNK
        for label in card.select('.label'):
            value = label.get_text(' ',strip=True)
            if value.startswith('Published by '): company = text(value[len('Published by '):]); break
        loc = card.select_one('.mjs-card__description p')
        title_tag = card.select_one('.mjs-card__tag[title]')
        dates = re.findall(r'\b\d{1,2}/\d{1,2}/\d{4}\b',title_tag.get('title','') if title_tag else '')
        salary = common.UNK
        for tag in card.select('.mjs-tag'):
            value = tag.get_text(' ',strip=True)
            if '£' in value: salary = salary_card(value); break
        rows.append({'job_id':SOURCE+':'+number,'source':SOURCE,'title':text(link.get_text(' ',strip=True)),
                     'company':company,'location':text(loc.get_text(' ',strip=True) if loc else ''),'salary':salary,
                     'description':common.UNK,'posted_date':uk_date(dates[0]) if dates else '',
                     'closing_date':uk_date(dates[1]) if len(dates)>1 else '','job_url':url,
                     'apply_url':urljoin(BASE,href) if href else common.UNK,
                     'raw_record':json.dumps({'card_html':str(card),'apply_href':href},ensure_ascii=False)})
    return rows

def parse_job_page(html,base_job):
    data = jsonld_job(html); row = dict(base_job)
    org = data.get('hiringOrganization') or {}
    if data.get('title'): row['title'] = text(data['title'])
    if isinstance(org,dict) and org.get('name'): row['company'] = text(org['name'])
    salary = (data.get('baseSalary') or {}).get('value') or {}
    if isinstance(salary,dict) and (salary.get('minValue') not in (None,'') or salary.get('maxValue') not in (None,'')):
        row['salary'] = salary_pair(salary.get('minValue'),salary.get('maxValue'),salary.get('unitText') or 'YEAR')
    row['posted_date'] = iso(data.get('datePosted')) or row['posted_date']
    row['closing_date'] = iso(data.get('validThrough')) or row['closing_date']
    row['description'] = plain_html(data.get('description') or '') or common.UNK
    return row

def stated_total(html):
    words = BeautifulSoup(html,'html.parser').get_text(' ',strip=True)
    match = re.search(r'\bShowing\s+[\d,]+\s*-\s*[\d,]+\s+of\s+([\d,]+)',words,re.I)
    return int(match.group(1).replace(',','')) if match else None

def fetch(url,method='GET',data=None):
    global _LAST
    parsed = parse_url(url)
    if parsed.scheme != 'https' or parsed.hostname != 'myjobscotland.gov.uk': raise ValueError('URL is outside the documented myjobscotland host')
    if parsed.path != '/search-jobs' and not (parsed.path.startswith('/councils/') and '/jobs/' in parsed.path): raise ValueError('URL is outside documented myjobscotland paths')
    if method != 'GET' or data is not None: raise ValueError('myjobscotland uses GET only')
    if _LAST is not None:
        wait = _DELAY - (time.monotonic()-_LAST)
        if wait > 0: time.sleep(wait)
    req = Request(url,headers={'User-Agent':UA},method='GET'); _LAST = time.monotonic()
    try:
        with urlopen(req,timeout=30) as response: body = response.read().decode('utf-8',errors='replace')
    except HTTPError as exc:
        if exc.code in (403,429,503): raise Blocked(f'HTTP {exc.code}; stopping without retry') from exc
        if 300 <= exc.code < 400: raise ValueError(f'HTTP {exc.code} redirect not followed; destination not documented') from exc
        raise
    if re.search(r'(?is)<title[^>]*>\s*(?:just a moment|verification|verify|access denied)|<h[12][^>]*>\s*(?:just a moment|verification required|verify (?:that )?you|access denied)|verify (?:that )?you are human|checking your browser',body): raise Blocked('Verification page detected; stopping without retry')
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

def record_closed(conn,seen):
    conn.execute('CREATE TABLE IF NOT EXISTS connector_closed (source TEXT NOT NULL, job_id TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(source,job_id))')
    for (job_id,) in conn.execute('SELECT job_id FROM jobs WHERE source=?',(SOURCE,)).fetchall():
        if job_id in seen: conn.execute('DELETE FROM connector_closed WHERE source=? AND job_id=?',(SOURCE,job_id))
        else: conn.execute('INSERT OR REPLACE INTO connector_closed VALUES (?,?,?)',(SOURCE,job_id,'absent from complete feed'))
    conn.commit()

def execute(fetch_fn,conn,csv_path,limit=None,pages=None,demo=False):
    stats = {'rows':{},'new':set(),'total':None,'pages':0,'complete':False}; code = 0; page = 0
    try:
        while True:
            html = fetch_fn(BASE+'/search-jobs?page='+str(page)); stats['pages'] += 1
            total = stated_total(html)
            if total is not None:
                if stats['total'] is not None and total != stats['total']:
                    print(f"WARNING: stated total changed from {stats['total']} to {total} during paging; no jobs will be closed.",flush=True); stats['shifted'] = True
                stats['total'] = total
            if stats['total'] is None: raise ValueError('myjobscotland list is missing the stated total')
            rows = parse_list_page(html); page_new = 0; omitted = False
            for row in rows:
                if row['job_id'] in stats['rows']: continue
                if limit is not None and len(stats['rows']) >= limit: omitted = True; break
                if not conn or not common.is_known(conn,SOURCE,row['job_id']): stats['new'].add(row['job_id']); page_new += 1
                row = save_row(conn,row) if conn else row; stats['rows'][row['job_id']] = row
                try:
                    row = parse_job_page(fetch_fn(row['job_url']),row); stats['streak'] = 0
                except ValueError as exc:
                    if not any(k in str(exc) for k in ('redirect not followed','JSON-LD','ld+json')): raise
                    stats['streak'] = stats.get('streak',0)+1; print('SKIPPED detail ('+str(exc)+'): '+row['job_url'],flush=True)
                    if stats['streak'] >= 3: raise ValueError('3 detail pages in a row failed ('+str(exc)+'); stopping')
                row = save_row(conn,row) if conn else row; stats['rows'][row['job_id']] = row
                if demo: print(json.dumps(row,ensure_ascii=False),flush=True)
            print(f'[{page+1}/{max(1,math.ceil(stats["total"]/25))}] page {page}: {len(rows)} jobs, {page_new} new',flush=True)
            if not rows:
                stats['complete'] = len(stats['rows']) == stats['total'] and not stats.get('shifted'); break
            if omitted or (limit is not None and len(stats['rows']) >= limit) or (pages is not None and stats['pages'] >= pages): break
            page += 1
        if stats['complete'] and conn: record_closed(conn,set(stats['rows']))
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
        n = len(stats['rows']); total = stats['total']
        if total is not None:
            print(f'collected {n} of {total}',flush=True)
            if n != total: print('WARNING: collected count differs from stated total; no jobs closed.',flush=True)
        descriptions = sum(r['description'] != common.UNK for r in stats['rows'].values())
        print(f"Summary: {n} jobs collected, {len(stats['new'])} new, {descriptions} with descriptions",flush=True)
    return code,stats

def fake_feed(total=3):
    visits = []
    def fake(url,method='GET',data=None):
        if '/search-jobs?page=' in url:
            page = int(url.rsplit('=',1)[1]); visits.append(page)
            indexes = {0:[0,1],1:[2],2:[]}.get(page,[])
            cards = ''.join(CARD_SAMPLE.replace('494353',str(494353+i)) for i in indexes)
            return f'Showing 1 - 2 of {total}' + cards
        return DETAIL_SAMPLE
    return fake,visits

def selftest():
    checks = 0
    def check(name,condition):
        nonlocal checks
        if not condition: raise AssertionError(name)
        checks += 1; print('PASS '+name,flush=True)
    try:
        row = parse_list_page(CARD_SAMPLE)[0]; detail = parse_job_page(DETAIL_SAMPLE,row)
        expected = {'job_id':'myjobscotland:494353','title':'Registered Manager (Permanent)(Full Time)','company':'Renfrewshire Council','location':'Mile End Centre, Paisley','salary':'£51,647 - £54,786','posted_date':'2026-10-27','closing_date':'2026-11-10','job_url':'https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353'}
        check('card and detail fixture expected fields',all(detail[k] == v for k,v in expected.items()))
        check('card date title uses UK day/month/year',row['posted_date'] == '2026-10-27' and row['closing_date'] == '2026-11-10')
        check('apply URL and description fixture',row['apply_url'] == 'https://myjobscotland.gov.uk/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628' and detail['description'] == 'Advert Registered Manager - Telecare & Community Alarms\nPrevious applicants need not apply.')
        no_salary = CARD_SAMPLE.replace('£51,647.00 - £54,786.00','Full Time')
        check('card without salary is unknown',parse_list_page(no_salary)[0]['salary'] == '_unknown_')
        check('equal and missing salary',salary_pair('34480','34480') == '£34,480' and salary_pair(None,None) == common.UNK)
        check('invalid and yearless dates are unknown',uk_date('10/11') == '' and iso('not-a-date') == '')
        blank = CARD_SAMPLE.replace('Mile End Centre, Paisley','').replace('Registered Manager (Permanent)(Full Time)</a>','</a>')
        edge = parse_list_page(blank)[0]
        check('empty location and title become unknown',edge['location'] == common.UNK and edge['title'] == common.UNK)
        def contract(r):
            return set(r) == KEYS and all(v is not None for v in r.values()) and r['source'] == SOURCE and r['job_id'].startswith('myjobscotland:') and all(not r[k] or iso(r[k]) == r[k] for k in ('posted_date','closing_date')) and isinstance(json.loads(r['raw_record']),dict) and all(r[k] != '' for k in ('title','company','location','salary','description','job_url','apply_url'))
        check('12-key contract for all fixtures',all(contract(r) for r in (row,detail,edge)))
        fake,visits = fake_feed(); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute(fake,None,None)
        check('zero-based paging stops at empty page',status == 0 and len(stats['rows']) == 3 and visits == [0,1,2] and stats['complete'] and 'WARNING' not in capture.getvalue() and all(contract(r) for r in stats['rows'].values()))
        fake,visits = fake_feed(4); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute(fake,None,None)
        check('mismatched total warns',status == 0 and 'WARNING' in capture.getvalue() and not stats['complete'])
        with tempfile.TemporaryDirectory() as tmp:
            conn = common.init_db(os.path.join(tmp,'test.sqlite')); path = os.path.join(tmp,'test.csv')
            save_row(conn,detail); save_row(conn,row)
            stored = conn.execute('SELECT description FROM jobs WHERE source=? AND job_id=?',(SOURCE,row['job_id'])).fetchone()[0]
            check('upsert and description preservation',conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0] == 1 and stored == detail['description'])
            common.export_csv(conn,SOURCE,path)
            with open(path,encoding='utf-8-sig',newline='') as f: reader = csv.DictReader(f); cols = reader.fieldnames; exported = list(reader)
            check('CSV columns and row count',cols == list(common.CSV_COLUMNS) and len(exported) == 1)
            other = dict(row); other['job_id'] = 'myjobscotland:123'; save_row(conn,other); record_closed(conn,{row['job_id']})
            check('complete-feed closure status',[entry[0] for entry in conn.execute('SELECT job_id FROM connector_closed').fetchall()] == [other['job_id']])
            fake,unused = fake_feed()
            with contextlib.redirect_stdout(io.StringIO()): partial,unused = execute(fake,conn,path,limit=1)
            check('limited feed closes no jobs',partial == 0 and [r[0] for r in conn.execute('SELECT job_id FROM connector_closed')] == [other['job_id']])
            if os.path.exists(path): os.remove(path)
            calls = []
            def blocked(url,method='GET',data=None): calls.append(url); raise Blocked('HTTP 403; stopping without retry')
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute(blocked,conn,path)
            check('403 exits 2, no retry, CSV retained',status == 2 and len(calls) == 1 and os.path.isfile(path) and conn.execute('SELECT COUNT(*) FROM connector_closed').fetchone()[0] == 1)
            conn.close()
        calls = []
        def fake_open(req,timeout): calls.append((req,timeout)); raise HTTPError(req.full_url,403,'blocked',{},None)
        global _LAST
        _LAST = None
        with patch(__name__+'.urlopen',fake_open):
            try: fetch(BASE+'/search-jobs?page=0')
            except Blocked: pass
            else: raise AssertionError('403 was not blocked')
        check('honest User-Agent, timeout and no retry',len(calls) == 1 and calls[0][0].get_header('User-agent') == UA and calls[0][1] == 30)
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self): return b'<title>Just a moment</title>'
        calls = []; _LAST = None
        def verify(req,timeout): calls.append(req); return Response()
        with patch(__name__+'.urlopen',verify):
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute(fetch,None,None)
        check('verification page exits 2 without retry',status == 2 and len(calls) == 1)
        blocked_statuses_ok = True
        for status_code in (403, 429, 503):
            attempts = []
            def blocked_open(req, timeout, status_code=status_code):
                attempts.append(req)
                raise HTTPError(req.full_url, status_code, 'blocked', {}, None)
            _LAST = None
            with patch(__name__+'.urlopen', blocked_open):
                try: fetch(BASE+'/search-jobs?page=0')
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
    global _DELAY
    p = CLIParser(description='Collect myjobscotland jobs and descriptions.')
    p.add_argument('--limit',type=positive_int); p.add_argument('--pages',type=positive_int); p.add_argument('--delay',type=float,default=MIN_DELAY)
    p.add_argument('--demo',action='store_true'); p.add_argument('--selftest',action='store_true'); args = p.parse_args(argv)
    if not math.isfinite(args.delay) or args.delay < MIN_DELAY: p.error('delay must be at least 1 second')
    _DELAY = args.delay
    if args.selftest: return selftest()
    if args.demo:
        print('DEMO: fixture data only; no internet requests or database writes.', flush=True)
        fake,unused = fake_feed(); return execute(fake,None,None,args.limit or 1,args.pages,True)[0]
    try:
        conn = common.init_db(DB_FILE)
        try: return execute(fetch,conn,CSV_FILE,args.limit,args.pages)[0]
        finally: conn.close()
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True); return 1

if __name__ == '__main__': sys.exit(main())
