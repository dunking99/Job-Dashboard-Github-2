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
from urllib.parse import urlencode, urljoin, urlparse, parse_qs
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from unittest.mock import patch
try:
    from bs4 import BeautifulSoup
except ModuleNotFoundError:
    print('ERROR: install beautifulsoup4 with: python -m pip install beautifulsoup4', file=sys.stderr, flush=True)
    sys.exit(1)

SOURCE = 'w4mp'
BASE = 'https://www.w4mpjobs.org'
LIST_URL = BASE+'/SearchJobs.aspx?search=alljobs'
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE,'w4mp.sqlite')
CSV_FILE = os.path.join(HERE,'w4mp_jobs.csv')
UA = 'PersonalJobFinder/1.0 (personal use)'
MIN_DELAY = 1.0
_DELAY = MIN_DELAY
_LAST = None
KEYS = {'job_id','source','title','company','location','salary','description','posted_date','closing_date','job_url','apply_url','raw_record'}
CARD_SAMPLE = '''<div itemscope itemtype="http://schema.org/JobPosting">
 <div class="jobadvertdetailbox" id="jobid"><strong><a href="JobDetails.aspx?jobid=100635" title="Look at full details of this job">100635</a></strong>/<span itemprop="title">Digital Campaign Manager</span>, for <span itemprop="hiringOrganization">Somerset Conservatives</span></div>
 <div class="jobadvertdetailbox" id="location" itemprop="jobLocation">Location: Somerset</div>
 <div class="jobadvertdetailbox" id="salary" itemprop="baseSalary">Salary: competitive</div>
 <div class="jobadvertdetailbox" id="dates">Posted on <span itemprop="datePosted">2 November 2026</span>, closes on 12 November 2026</div>
</div>'''
DETAIL_SAMPLE = '''<h1>Job Details</h1><p>Reference : 100635</p><p>Date Added : 2 November 2026</p><p>Closing Date : 12 November 2026</p><p>Job Title : Digital Campaign Manager</p><p>Working For : Somerset Conservatives</p><p>Location : Somerset</p><p>Salary : competitive</p><p>Length of Contract : Until May 2027</p><h2>Job Details</h2><p>Somerset Conservatives are looking for an ambitious, creative and motivated Digital Campaign Manager to help deliver a high-impact digital campaign ahead of the May 2027 local elections.</p>'''
MONTHS = {'january':1,'february':2,'march':3,'april':4,'may':5,'june':6,'july':7,'august':8,'september':9,'october':10,'november':11,'december':12}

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
    match = re.fullmatch(r'\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\s*',value or '')
    if not match: return ''
    try: return dt.date(int(match.group(3)),MONTHS[match.group(2).lower()],int(match.group(1))).isoformat()
    except (KeyError,ValueError): return ''

def plain_html(value):
    soup = BeautifulSoup(value or '','html.parser')
    for tag in soup(['script','style']): tag.decompose()
    for tag in soup.find_all(['p','li','br','div','h1','h2','h3']):
        tag.insert_before('\n')
        if tag.name != 'br': tag.insert_after('\n')
    return '\n'.join(x for x in (re.sub(r'\s+',' ',line).strip() for line in soup.get_text().splitlines()) if x)

def parse_list_page(html):
    soup = BeautifulSoup(html,'html.parser'); rows = []
    for card in soup.select('[itemscope][itemtype="http://schema.org/JobPosting"]'):
        link = card.select_one('a[href*="JobDetails.aspx?jobid="]')
        if not link: raise ValueError('W4MP card has no JobDetails jobid link')
        number = parse_qs(urlparse(link['href']).query).get('jobid',[''])[0]
        if not number.isdigit(): raise ValueError('W4MP card has no numeric jobid')
        title = card.select_one('[itemprop="title"]'); org = card.select_one('[itemprop="hiringOrganization"]')
        loc = card.select_one('[itemprop="jobLocation"]'); pay = card.select_one('[itemprop="baseSalary"]'); posted = card.select_one('[itemprop="datePosted"]')
        location = re.sub(r'^Location:\s*','',loc.get_text(' ',strip=True),flags=re.I) if loc else ''
        salary = re.sub(r'^Salary:\s*','',pay.get_text(' ',strip=True),flags=re.I) if pay else ''
        card_words = card.get_text(' ',strip=True)
        close = re.search(r'closes on\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})',card_words,re.I)
        url = urljoin(BASE+'/',link['href'])
        rows.append({'job_id':SOURCE+':'+number,'source':SOURCE,'title':text(title.get_text(' ',strip=True) if title else ''),
                     'company':text(org.get_text(' ',strip=True) if org else ''),'location':text(location),'salary':text(salary),
                     'description':common.UNK,'posted_date':uk_date(posted.get_text(' ',strip=True) if posted else ''),
                     'closing_date':uk_date(close.group(1)) if close else '','job_url':url,'apply_url':common.UNK,
                     'raw_record':json.dumps({'card_html':str(card)},ensure_ascii=False)})
    return rows

def parse_job_page(html,base_job):
    soup = BeautifulSoup(html,'html.parser')
    for tag in soup(['script','style']): tag.decompose()
    lines = [re.sub(r'\s+',' ',line).strip() for line in soup.get_text('\n',strip=True).splitlines()]
    lines = [line for line in lines if line]
    headings = [i for i,line in enumerate(lines) if line == 'Job Details']
    if len(headings) < 2: raise ValueError('W4MP detail is missing the second Job Details heading')
    before = '\n'.join(lines[:headings[1]])
    def field(label):
        match = re.search(r'(?:^|\n)'+re.escape(label)+r'\s*:\s*([^\n]+)',before,re.I)
        return match.group(1).strip() if match else ''
    reference = field('Reference')
    if reference and reference != base_job['job_id'].split(':',1)[1]: raise ValueError('W4MP detail reference does not match list')
    row = dict(base_job)
    for label,key in [('Job Title','title'),('Working For','company'),('Location','location'),('Salary','salary')]:
        value = field(label)
        if value: row[key] = text(value)
    row['posted_date'] = uk_date(field('Date Added')) or row['posted_date']
    row['closing_date'] = uk_date(field('Closing Date')) or row['closing_date']
    row['description'] = '\n'.join(lines[headings[1]+1:]).strip() or common.UNK
    raw = json.loads(row['raw_record']); raw['length_of_contract'] = text(field('Length of Contract'))
    row['raw_record'] = json.dumps(raw,ensure_ascii=False)
    return row

def stated_total(html):
    words = BeautifulSoup(html,'html.parser').get_text(' ',strip=True)
    match = re.search(r'\b([\d,]+)\s+jobs\b',words,re.I)
    return int(match.group(1).replace(',','')) if match else None

def next_postback(html):
    soup = BeautifulSoup(html,'html.parser'); next_link = None
    for link in soup.find_all('a',href=True):
        if link.get_text(' ',strip=True) == 'Next Page': next_link = link; break
    if next_link is None: return None
    match = re.fullmatch(r"\s*javascript:__doPostBack\(\s*'([^']+)'\s*,\s*''\s*\)\s*;?\s*",next_link['href'],re.I)
    if not match: raise ValueError('W4MP Next Page postback format is unknown')
    form = {}
    for name in ('__VIEWSTATE','__EVENTVALIDATION','__VIEWSTATEGENERATOR'):
        node = soup.find('input',attrs={'name':name})
        if node is None or not node.has_attr('value'): raise ValueError('W4MP Next Page missing hidden field '+name)
        form[name] = node['value']
    form['__EVENTTARGET'] = match.group(1); form['__EVENTARGUMENT'] = ''
    return form

def fetch(url,method='GET',data=None):
    global _LAST
    parsed = parse_url(url)
    if parsed.scheme != 'https' or parsed.hostname != 'www.w4mpjobs.org': raise ValueError('URL is outside the documented w4mp host')
    if parsed.path not in ('/SearchJobs.aspx','/JobDetails.aspx') or (parsed.path == '/SearchJobs.aspx' and url != LIST_URL) or (method == 'POST' and url != LIST_URL): raise ValueError('URL is outside documented W4MP paths')
    if _LAST is not None:
        wait = _DELAY-(time.monotonic()-_LAST)
        if wait > 0: time.sleep(wait)
    headers = {'User-Agent':UA}; payload = None
    if data is not None:
        if method != 'POST': raise ValueError('W4MP form data requires POST')
        payload = urlencode(data).encode('utf-8'); headers['Content-Type'] = 'application/x-www-form-urlencoded'
    req = Request(url,data=payload,headers=headers,method=method); _LAST = time.monotonic()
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
    old = conn.execute('SELECT '+','.join(fields)+',raw_record FROM jobs WHERE source=? AND job_id=?', (SOURCE, job['job_id'])).fetchone()
    item = dict(job)
    if old:
        for field, previous in zip(fields, old[:len(fields)]):
            if item[field] in ('', common.UNK) and previous and previous != common.UNK:
                item[field] = previous
        previous_raw = json.loads(old[-1]); current_raw = json.loads(item['raw_record'])
        previous_length = previous_raw.get('length_of_contract')
        if previous_length and previous_length != common.UNK and current_raw.get('length_of_contract', common.UNK) == common.UNK:
            current_raw['length_of_contract'] = previous_length
            item['raw_record'] = json.dumps(current_raw, ensure_ascii=False)
    common.save_job(conn, item)
    return item

def record_closed(conn,seen):
    conn.execute('CREATE TABLE IF NOT EXISTS connector_closed (source TEXT NOT NULL, job_id TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(source,job_id))')
    for (job_id,) in conn.execute('SELECT job_id FROM jobs WHERE source=?',(SOURCE,)).fetchall():
        if job_id in seen: conn.execute('DELETE FROM connector_closed WHERE source=? AND job_id=?',(SOURCE,job_id))
        else: conn.execute('INSERT OR REPLACE INTO connector_closed VALUES (?,?,?)',(SOURCE,job_id,'absent from complete feed'))
    conn.commit()

def execute(fetch_fn,conn,csv_path,limit=None,pages=None,demo=False):
    stats = {'rows':{},'new':set(),'total':None,'pages':0,'complete':False}; code = 0; form = None
    try:
        while True:
            page = stats['pages']+1
            html = fetch_fn(LIST_URL,method='POST',data=form) if form is not None else fetch_fn(LIST_URL)
            stats['pages'] += 1
            total = stated_total(html)
            if total is not None:
                if stats['total'] is not None and stats['total'] != total: raise ValueError('W4MP total changed during paging')
                stats['total'] = total
            if stats['total'] is None: raise ValueError('W4MP list is missing the stated number of jobs')
            rows = parse_list_page(html); next_form = next_postback(html); new = 0; omitted = False; previous = len(stats['rows'])
            for row in rows:
                if row['job_id'] in stats['rows']: continue
                if limit is not None and len(stats['rows']) >= limit: omitted = True; break
                if not conn or not common.is_known(conn,SOURCE,row['job_id']): stats['new'].add(row['job_id']); new += 1
                row = save_row(conn,row) if conn else row; stats['rows'][row['job_id']] = row
                row = parse_job_page(fetch_fn(row['job_url']),row)
                row = save_row(conn,row) if conn else row; stats['rows'][row['job_id']] = row
                if demo: print(json.dumps(row,ensure_ascii=False),flush=True)
            print(f'[{page}/{max(1,math.ceil(stats["total"]/20))}] page {page}: {len(rows)} jobs, {new} new',flush=True)
            if omitted: break
            if next_form is None:
                stats['complete'] = len(stats['rows']) == stats['total']; break
            if not rows or len(stats['rows']) == previous: raise ValueError('W4MP next page made no progress')
            if (limit is not None and len(stats['rows']) >= limit) or (pages is not None and stats['pages'] >= pages): break
            form = next_form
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
        n,total = len(stats['rows']),stats['total']
        if total is not None:
            print(f'collected {n} of {total}',flush=True)
            if n != total: print('WARNING: collected count differs from stated total; no jobs closed.',flush=True)
        descriptions = sum(r['description'] != common.UNK for r in stats['rows'].values())
        print(f"Summary: {n} jobs collected, {len(stats['new'])} new, {descriptions} with descriptions",flush=True)
    return code,stats

def fake_feed(total=45):
    visits = []
    def fake(url,method='GET',data=None):
        if url == LIST_URL:
            page = len(visits); visits.append((method,dict(data) if data else None))
            if page == 0 and method != 'GET': raise ValueError('First page must be GET')
            if page > 0:
                if method != 'POST' or data != {'__VIEWSTATE':f'view&{page}','__EVENTVALIDATION':f'valid{page}','__VIEWSTATEGENERATOR':f'generator{page}','__EVENTTARGET':'ctl00$MainContent$DataPager1$ctl02$ctl00','__EVENTARGUMENT':''}: raise ValueError('Incorrect postback state')
            indexes = [range(0,20),range(20,40),range(40,45)][page]
            cards = ''.join(CARD_SAMPLE.replace('100635',str(100635+i)) for i in indexes)
            if page < 2:
                n = page+1
                form = f'<input name="__VIEWSTATE" value="view&amp;{n}"><input name="__EVENTVALIDATION" value="valid{n}"><input name="__VIEWSTATEGENERATOR" value="generator{n}"><a href="javascript:__doPostBack(&#39;ctl00$MainContent$DataPager1$ctl02$ctl00&#39;,&#39;&#39;)">Next Page</a>'
            else: form = ''
            return f'{total} jobs '+cards+form
        number = parse_qs(urlparse(url).query).get('jobid',[''])[0]
        return DETAIL_SAMPLE.replace('100635',number)
    return fake,visits

def selftest():
    checks = 0
    def check(name,condition):
        nonlocal checks
        if not condition: raise AssertionError(name)
        checks += 1; print('PASS '+name,flush=True)
    try:
        row = parse_list_page(CARD_SAMPLE)[0]; detail = parse_job_page(DETAIL_SAMPLE,row)
        expected = {'job_id':'w4mp:100635','title':'Digital Campaign Manager','company':'Somerset Conservatives','location':'Somerset','salary':'competitive','posted_date':'2026-11-02','closing_date':'2026-11-12','job_url':'https://www.w4mpjobs.org/JobDetails.aspx?jobid=100635'}
        check('card and detail fixture expected fields',all(detail[k] == v for k,v in expected.items()))
        check('advert after second heading',detail['description'] == 'Somerset Conservatives are looking for an ambitious, creative and motivated Digital Campaign Manager to help deliver a high-impact digital campaign ahead of the May 2027 local elections.')
        check('length of contract retained in raw record',json.loads(detail['raw_record'])['length_of_contract'] == 'Until May 2027')
        check('dates require a year and valid English month',uk_date('2 November') == '' and uk_date('2 November 2026') == '2026-11-02' and uk_date('31 February 2026') == '')
        blank = CARD_SAMPLE.replace('Salary: competitive','Salary:').replace('Location: Somerset','Location:')
        missing = parse_list_page(blank)[0]
        check('empty salary and location become unknown',missing['salary'] == common.UNK and missing['location'] == common.UNK)
        check('missing next link stops paging',next_postback(CARD_SAMPLE) is None)
        fake,visits = fake_feed(); first = fake(LIST_URL); form = next_postback(first)
        check('HTML-unescaped hidden fields and target',form == {'__VIEWSTATE':'view&1','__EVENTVALIDATION':'valid1','__VIEWSTATEGENERATOR':'generator1','__EVENTTARGET':'ctl00$MainContent$DataPager1$ctl02$ctl00','__EVENTARGUMENT':''})
        def contract(r):
            return set(r) == KEYS and all(v is not None for v in r.values()) and r['source'] == SOURCE and r['job_id'].startswith('w4mp:') and all(not r[k] or iso(r[k]) == r[k] for k in ('posted_date','closing_date')) and isinstance(json.loads(r['raw_record']),dict) and all(r[k] != '' for k in ('title','company','location','salary','description','job_url','apply_url'))
        check('12-key contract for all fixtures',all(contract(r) for r in (row,detail,missing)))
        fake,visits = fake_feed(); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute(fake,None,None)
        check('postback paging 20 + 20 + 5',status == 0 and len(stats['rows']) == 45 and [v[0] for v in visits] == ['GET','POST','POST'] and stats['complete'] and 'WARNING' not in capture.getvalue() and all(contract(r) for r in stats['rows'].values()))
        fake,visits = fake_feed(50); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute(fake,None,None)
        check('mismatched total warns',status == 0 and len(stats['rows']) == 45 and 'WARNING' in capture.getvalue() and not stats['complete'])
        with tempfile.TemporaryDirectory() as tmp:
            conn = common.init_db(os.path.join(tmp,'test.sqlite')); path = os.path.join(tmp,'test.csv')
            save_row(conn,detail); save_row(conn,row)
            stored = conn.execute('SELECT description,raw_record FROM jobs WHERE source=? AND job_id=?',(SOURCE,row['job_id'])).fetchone()
            check('upsert preserves description and contract length',conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0] == 1 and stored[0] == detail['description'] and json.loads(stored[1])['length_of_contract'] == 'Until May 2027')
            common.export_csv(conn,SOURCE,path)
            with open(path,encoding='utf-8',newline='') as f: reader = csv.DictReader(f); cols = reader.fieldnames; exported = list(reader)
            check('CSV columns and row count',cols == list(common.CSV_COLUMNS) and len(exported) == 1)
            other = dict(row); other['job_id'] = 'w4mp:123'; save_row(conn,other); record_closed(conn,{row['job_id']})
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
            try: fetch(LIST_URL,'POST',{'__EVENTTARGET':'x'})
            except Blocked: pass
            else: raise AssertionError('403 was not blocked')
        check('honest User-Agent, form content type and no retry',len(calls) == 1 and calls[0][0].get_header('User-agent') == UA and calls[0][0].get_header('Content-type') == 'application/x-www-form-urlencoded' and calls[0][1] == 30)
        class Response:
            def __init__(self,body): self.body = body
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self): return self.body
        calls = []; _LAST = None
        def verify(req,timeout): calls.append(req); return Response(b'<title>Just a moment</title>')
        with patch(__name__+'.urlopen',verify):
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute(fetch,None,None)
        check('verification page exits 2 without retry',status == 2 and len(calls) == 1)
        _LAST = None
        with patch(__name__+'.urlopen',lambda req,timeout:Response(b'<p>reCAPTCHA on advert submission</p>')):
            ignored = fetch(LIST_URL)
        check('irrelevant reCAPTCHA word is not treated as a block','reCAPTCHA' in ignored)
        blocked_statuses_ok = True
        for status_code in (403, 429, 503):
            attempts = []
            def blocked_open(req, timeout, status_code=status_code):
                attempts.append(req)
                raise HTTPError(req.full_url, status_code, 'blocked', {}, None)
            _LAST = None
            with patch(__name__+'.urlopen', blocked_open):
                try: fetch(LIST_URL)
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
    p = CLIParser(description='Collect W4MP alljobs using ASP.NET postbacks.')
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
