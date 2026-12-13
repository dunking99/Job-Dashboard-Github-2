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
import html as html_lib
import io
import json
import math
import re
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlparse as parse_url
from urllib.parse import urljoin, urlparse, parse_qs
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from unittest.mock import patch
try:
    from bs4 import BeautifulSoup
except ModuleNotFoundError:
    print('ERROR: install beautifulsoup4 with: python -m pip install beautifulsoup4', file=sys.stderr, flush=True)
    sys.exit(1)

SOURCE = 'jobsgopublic'
BASE = 'https://www.jobsgopublic.com'
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE,'jobsgopublic.sqlite')
CSV_FILE = os.path.join(HERE,'jobsgopublic_jobs.csv')
UA = 'PersonalJobFinder/1.0 (personal use)'
MIN_DELAY = 2.0
_DELAY = MIN_DELAY
_LAST = None
KEYS = {'job_id','source','title','company','location','salary','description','posted_date','closing_date','job_url','apply_url','raw_record'}
CARD_SAMPLE = '''<div class="jcl-job-teaser-content">
 <div class="jcl-job-teaser-title"><a data-avoid-redirect="true" href="/job/senior-economic-development-tourism-officer-103898">Senior Economic Development &amp; Tourism Officer</a></div>
 <div class="jcl-job-teaser-company"><div class="jobTeaser_companyName___rhEr"><a id="job-teaser-company-link" href="/organization/ashford-borough-council">Ashford Borough Council</a></div></div>
 <div class="jcl-job-teaser-location" data-testid="jcl-job-teaser-location"><span class="popoverlist-no-list-item">Ashford</span></div>
 <div class="jcl-job-teaser-remote">Hybrid</div>
 <div class="jcl-job-teaser-salary">£42,552 - £45,858 per year</div>
</div>'''
DETAIL_SAMPLE = '''<script type="application/ld+json">{"@type":"JobPosting","title":"Senior Workforce Project Lead","datePosted":"2026-10-30T11:14:21+00:00","validThrough":"2026-11-09T23:59:21+00:00","employmentType":"FULL_TIME","hiringOrganization":{"name":"Royal College of Pathologists"},"jobLocation":{"address":{"addressLocality":"City of London","addressCountry":"GB","addressRegion":"","postalCode":""}},"baseSalary":{"value":{"unitText":"YEAR","value":"","minValue":44694,"maxValue":44694}},"description":"&lt;p&gt;&lt;strong&gt;Senior Workforce Project Lead&lt;/strong&gt;&lt;br&gt;&lt;strong&gt;£44,694&lt;/strong&gt;&lt;/p&gt;"}</script>'''
SIZE_NOTICE = 'Jobs Go Public: observed 9,252 jobs, about 926 list pages; at 2 seconds/request the list alone takes about 31.2 minutes and job details about 5 hours.'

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

def plain_html(value):
    soup = BeautifulSoup(html_lib.unescape(value or ''),'html.parser')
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
        value = common.money(low,None if low is not None and low == high else high) or common.UNK
        suffix = {'YEAR':'','HOUR':' per hour','DAY':' per day','MONTH':' per month','WEEK':' per week'}.get(str(unit).upper())
        if suffix is None: raise ValueError('Unknown salary period')
        return value+suffix
    except (TypeError,ValueError) as exc: raise ValueError('Invalid salary or salary period') from exc

def salary_card(value):
    value = value.strip()
    if not value: return common.UNK
    match = re.search(r'£\s*([\d,]+(?:\.\d+)?)\s*(?:(?:-|–|to)\s*£?\s*([\d,]+(?:\.\d+)?))?',value,re.I)
    if not match: return value
    period = re.search(r'\bper\s+(hour|day|month|week|year)\b',value,re.I)
    return salary_pair(match.group(1),match.group(2),period.group(1).upper() if period else 'YEAR')

def jsonld_job(html):
    soup = BeautifulSoup(html,'html.parser'); candidates = []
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
    for card in soup.select('.jcl-job-teaser-content'):
        link = card.select_one('.jcl-job-teaser-title a[href]')
        if not link: raise ValueError('Jobs Go Public card has no job link')
        url = urljoin(BASE,link['href']); match = re.search(r'-(\d+)/?$',url)
        if not match: raise ValueError('Jobs Go Public job link has no numeric id')
        for icon in card.find_all('svg'): icon.decompose()  # live cards carry icons whose hidden <title> text ("location") leaked into the fields
        org = card.select_one('.jcl-job-teaser-company'); loc = card.select_one('.jcl-job-teaser-location'); salary = card.select_one('.jcl-job-teaser-salary')
        rows.append({'job_id':SOURCE+':'+match.group(1),'source':SOURCE,'title':text(link.get_text(' ',strip=True)),
                     'company':text(org.get_text(' ',strip=True) if org else ''),'location':text(loc.get_text(' ',strip=True) if loc else ''),
                     'salary':salary_card(salary.get_text(' ',strip=True) if salary else ''),'description':common.UNK,
                     'posted_date':'','closing_date':'','job_url':url,'apply_url':common.UNK,
                     'raw_record':json.dumps({'card_html':str(card)},ensure_ascii=False)})
    return rows

def parse_job_page(html,base_job):
    data = jsonld_job(html); row = dict(base_job)
    if data.get('title'): row['title'] = text(data['title'])
    org = data.get('hiringOrganization') or {}
    if isinstance(org,dict) and org.get('name'): row['company'] = text(org['name'])
    locations = data.get('jobLocation') or []
    if isinstance(locations,dict): locations = [locations]
    places = []
    for location in locations:
        if not isinstance(location,dict): raise ValueError('Invalid Jobs Go Public jobLocation')
        address = location.get('address') or {}; place = str(address.get('addressLocality') or '').strip()
        if place and place not in places: places.append(place)
    if places: row['location'] = '; '.join(places)
    salary = (data.get('baseSalary') or {}).get('value') or {}
    if isinstance(salary,dict) and (salary.get('minValue') not in (None,'') or salary.get('maxValue') not in (None,'')):
        row['salary'] = salary_pair(salary.get('minValue'),salary.get('maxValue'),salary.get('unitText') or 'YEAR')
    row['posted_date'] = iso(data.get('datePosted')); row['closing_date'] = iso(data.get('validThrough'))
    row['description'] = plain_html(data.get('description') or '') or common.UNK
    return row

def stated_total(html):
    words = BeautifulSoup(html,'html.parser').get_text(' ',strip=True)
    match = re.search(r'\b([\d,]+)\s+jobs\b',words,re.I)
    return int(match.group(1).replace(',','')) if match else None

def fetch(url,method='GET',data=None):
    global _LAST
    parsed = parse_url(url)
    if parsed.scheme != 'https' or parsed.hostname != 'www.jobsgopublic.com': raise ValueError('URL is outside the documented jobsgopublic host')
    if parsed.path != '/jobs' and not parsed.path.startswith('/job/'): raise ValueError('URL is outside permitted Jobs Go Public paths')
    if method != 'GET' or data is not None: raise ValueError('Jobs Go Public uses GET only')
    if urlparse(url).path.startswith('/api/gmapi'): raise ValueError('robots.txt disallows /api/gmapi')
    if _LAST is not None:
        wait = _DELAY-(time.monotonic()-_LAST)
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

def mark_expired(conn,today=None):
    today = today or dt.date.today().isoformat()
    conn.execute('CREATE TABLE IF NOT EXISTS connector_closed (source TEXT NOT NULL, job_id TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(source,job_id))')
    for job_id,closing in conn.execute('SELECT job_id,closing_date FROM jobs WHERE source=?',(SOURCE,)).fetchall():
        if iso(closing) and closing < today: conn.execute('INSERT OR REPLACE INTO connector_closed VALUES (?,?,?)',(SOURCE,job_id,'closing date passed'))
        elif iso(closing): conn.execute('DELETE FROM connector_closed WHERE source=? AND job_id=?',(SOURCE,job_id))
    conn.commit()

def prepare_progress(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS connector_progress (source TEXT PRIMARY KEY, last_page INTEGER NOT NULL, stated_total INTEGER)')
    conn.execute('CREATE TABLE IF NOT EXISTS connector_run_seen (source TEXT NOT NULL, job_id TEXT NOT NULL, PRIMARY KEY(source,job_id))')
    found = conn.execute('SELECT last_page,stated_total FROM connector_progress WHERE source=?',(SOURCE,)).fetchone()
    if found is None:
        conn.execute('DELETE FROM connector_run_seen WHERE source=?',(SOURCE,))
        conn.execute('INSERT INTO connector_progress VALUES (?,0,NULL)',(SOURCE,)); conn.commit()
        return 0,None
    return found[0],found[1]

def execute_list(fetch_fn,conn,csv_path,limit=None,pages=None,demo=False):
    stats = {'rows':{},'new':set(),'pages':0,'total':None,'complete':False,'cumulative':0}; code = 0; seen = set()
    try:
        last,total = prepare_progress(conn) if conn else (0,None)
        stats['total'] = total; page = last+1
        if last: print(f'Resuming after completed page {last}.',flush=True)
        while True:
            url = BASE+'/jobs'+('' if page == 1 else '?page='+str(page)); html = fetch_fn(url); stats['pages'] += 1
            total = stated_total(html)
            if total is not None:
                if stats['total'] is not None and stats['total'] != total: print('WARNING: stated total changed during the resumed crawl; results may have shifted.', flush=True)
                stats['total'] = total
            if stats['total'] is None: raise ValueError('Jobs Go Public list is missing the stated number of jobs')
            rows = parse_list_page(html); new = 0; omitted = False
            for row in rows:
                if row['job_id'] in stats['rows']: continue
                if limit is not None and len(stats['rows']) >= limit: omitted = True; break
                if not conn or not common.is_known(conn,SOURCE,row['job_id']): stats['new'].add(row['job_id']); new += 1
                row = save_row(conn,row) if conn else row; stats['rows'][row['job_id']] = row; seen.add(row['job_id'])
                if conn:
                    conn.execute('INSERT OR IGNORE INTO connector_run_seen VALUES (?,?)',(SOURCE,row['job_id'])); conn.commit()
                if demo: print(json.dumps(row,ensure_ascii=False),flush=True)
            print(f'[{page}/{max(1,math.ceil(stats["total"]/10))}] page {page}: {len(rows)} jobs, {new} new',flush=True)
            if not omitted and conn:
                conn.execute('UPDATE connector_progress SET last_page=?,stated_total=? WHERE source=?',(page,stats['total'],SOURCE)); conn.commit()
            if not rows:
                stats['complete'] = True; break
            if omitted or (limit is not None and len(stats['rows']) >= limit) or (pages is not None and stats['pages'] >= pages): break
            page += 1
    except Blocked as exc:
        print('BLOCKED: '+str(exc),flush=True); code = 2
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True); code = 1
    finally:
        if conn:
            try:
                stats['cumulative'] = conn.execute('SELECT COUNT(*) FROM connector_run_seen WHERE source=?',(SOURCE,)).fetchone()[0]
                if stats['complete']:
                    conn.execute('DELETE FROM connector_progress WHERE source=?',(SOURCE,)); conn.execute('DELETE FROM connector_run_seen WHERE source=?',(SOURCE,)); conn.commit()
                mark_expired(conn)
            except Exception as exc:
                print('ERROR updating progress or closure status: '+str(exc),flush=True)
                if code != 2: code = 1
            try: common.export_csv(conn,SOURCE,csv_path)
            except Exception as exc:
                print('ERROR writing CSV: '+str(exc),flush=True)
                if code != 2: code = 1
        else: stats['cumulative'] = len(seen)
        if stats['total'] is not None:
            print(f"collected {stats['cumulative']} of {stats['total']} across this resumed crawl",flush=True)
            if stats['cumulative'] != stats['total']: print('WARNING: collected count differs from stated total.',flush=True)
        descriptions = sum(r['description'] != common.UNK for r in stats['rows'].values())
        print(f"Summary: {len(stats['rows'])} jobs collected this run, {len(stats['new'])} new, {descriptions} with descriptions; pages read: {stats['pages']}",flush=True)
    return code,stats

def read_ids(path):
    with open(path,encoding='utf-8-sig') as f: values = [line.strip() for line in f if line.strip()]
    result = []
    for value in values:
        number = value.split(':',1)[1] if value.startswith(SOURCE+':') else value
        if not number.isdigit(): raise ValueError('IDs file must contain one numeric job ID per line')
        job_id = SOURCE+':'+number
        if job_id not in result: result.append(job_id)
    if not result: raise ValueError('IDs file contains no job IDs')
    return result

def execute_details(fetch_fn,conn,csv_path,ids=None,limit=None,demo=False):
    stats = {'rows':{},'new':set()}; code = 0
    try:
        if ids is None and limit is None: raise ValueError('--details requires --ids-file or --limit')
        keys = ['job_id','source','title','company','location','salary','description','posted_date','closing_date','job_url','apply_url','raw_record']
        if ids is None:
            ids = [r[0] for r in conn.execute('SELECT job_id FROM jobs WHERE source=? ORDER BY job_id LIMIT ?',(SOURCE,limit)).fetchall()]
        if limit is not None: ids = ids[:limit]
        if not ids: raise ValueError('No saved list jobs available for details; run --list first')
        selected = []
        for job_id in ids:
            row = conn.execute('SELECT '+','.join(keys)+' FROM jobs WHERE source=? AND job_id=?',(SOURCE,job_id)).fetchone()
            if not row: raise ValueError('No saved list URL for '+job_id+'; run --list first')
            item = dict(zip(keys,row))
            if not item['job_url'] or item['job_url'] == common.UNK: raise ValueError('No saved list URL for '+job_id)
            selected.append(item)
        for i,row in enumerate(selected,1):
            row = parse_job_page(fetch_fn(row['job_url']),row); row = save_row(conn,row); stats['rows'][row['job_id']] = row
            if demo: print(json.dumps(row,ensure_ascii=False),flush=True)
            print(f'[{i}/{len(selected)}] detail {row["job_id"]}',flush=True)
    except Blocked as exc:
        print('BLOCKED: '+str(exc),flush=True); code = 2
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True); code = 1
    finally:
        try: mark_expired(conn)
        except Exception as exc:
            print('ERROR updating closure status: '+str(exc),flush=True)
            if code != 2: code = 1
        try: common.export_csv(conn,SOURCE,csv_path)
        except Exception as exc:
            print('ERROR writing CSV: '+str(exc),flush=True)
            if code != 2: code = 1
        descriptions = sum(r['description'] != common.UNK for r in stats['rows'].values())
        print(f"Summary: {len(stats['rows'])} jobs collected, 0 new, {descriptions} with descriptions",flush=True)
    return code,stats

def fake_feed(total=3):
    visits = []
    def fake(url,method='GET',data=None):
        if url == BASE+'/jobs' or url.startswith(BASE+'/jobs?page='):
            page = int(parse_qs(urlparse(url).query).get('page',['1'])[0]); visits.append(page)
            indexes = {1:[0,1],2:[2],3:[]}.get(page,[])
            return f'{total} jobs '+''.join(CARD_SAMPLE.replace('103898',str(103898+i)) for i in indexes)
        return DETAIL_SAMPLE
    return fake,visits

def synthetic_card_detail():
    # The pack provides no detail for card 103898; this is a labelled test fixture.
    data = {'@type':'JobPosting','title':'Senior Economic Development & Tourism Officer',
            'hiringOrganization':{'name':'Ashford Borough Council'},'description':'<p>Fixture description</p>'}
    return '<script type="application/ld+json">'+json.dumps(data,ensure_ascii=False)+'</script>'

def selftest():
    checks = 0
    def check(name,condition):
        nonlocal checks
        if not condition: raise AssertionError(name)
        checks += 1; print('PASS '+name,flush=True)
    try:
        row = parse_list_page(CARD_SAMPLE)[0]
        expected_card = {'job_id':'jobsgopublic:103898','title':'Senior Economic Development & Tourism Officer','company':'Ashford Borough Council','location':'Ashford','salary':'£42,552 - £45,858','posted_date':'','closing_date':'','description':'_unknown_'}
        check('list card fixture expected fields',all(row[k] == v for k,v in expected_card.items()))
        base = dict(row); base['job_id'] = 'jobsgopublic:113533'
        detail = parse_job_page(DETAIL_SAMPLE,base)
        expected_detail = {'job_id':'jobsgopublic:113533','title':'Senior Workforce Project Lead','company':'Royal College of Pathologists','location':'City of London','salary':'£44,694','posted_date':'2026-10-30','closing_date':'2026-11-09'}
        check('detail fixture expected fields',all(detail[k] == v for k,v in expected_detail.items()))
        check('HTML-escaped HTML decoded and stripped',detail['description'].startswith('Senior Workforce Project Lead') and '&lt;' not in detail['description'] and '<p>' not in detail['description'])
        check('missing and nonannual salary',salary_card('') == common.UNK and salary_card('£20 per hour') == '£20 per hour' and salary_pair(None,None) == common.UNK)
        check('only stable teaser classes used',row['job_url'] == 'https://www.jobsgopublic.com/job/senior-economic-development-tourism-officer-103898')
        def contract(r):
            return set(r) == KEYS and all(v is not None for v in r.values()) and r['source'] == SOURCE and r['job_id'].startswith('jobsgopublic:') and all(not r[k] or iso(r[k]) == r[k] for k in ('posted_date','closing_date')) and isinstance(json.loads(r['raw_record']),dict) and all(r[k] != '' for k in ('title','company','location','salary','description','job_url','apply_url'))
        check('12-key contract for both fixtures',all(contract(r) for r in (row,detail)))
        fake,visits = fake_feed(); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute_list(fake,None,None)
        check('paging visits all pages through empty',status == 0 and len(stats['rows']) == 3 and visits == [1,2,3] and stats['cumulative'] == 3 and 'WARNING' not in capture.getvalue() and all(contract(r) for r in stats['rows'].values()))
        fake,visits = fake_feed(4); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute_list(fake,None,None)
        check('mismatched total warns',status == 0 and stats['cumulative'] == 3 and 'WARNING' in capture.getvalue())
        with tempfile.TemporaryDirectory() as tmp:
            conn = common.init_db(os.path.join(tmp,'test.sqlite')); path = os.path.join(tmp,'test.csv')
            save_row(conn,detail); save_row(conn,base)
            stored = conn.execute('SELECT description,posted_date,closing_date FROM jobs WHERE source=? AND job_id=?',(SOURCE,base['job_id'])).fetchone()
            check('upsert preserves description and detail dates',conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0] == 1 and tuple(stored) == (detail['description'],'2026-10-30','2026-11-09'))
            common.export_csv(conn,SOURCE,path)
            with open(path,encoding='utf-8-sig',newline='') as f: reader = csv.DictReader(f); cols = reader.fieldnames; exported = list(reader)
            check('CSV columns and row count',cols == list(common.CSV_COLUMNS) and len(exported) == 1)
            mark_expired(conn,'2026-11-10')
            check('closed only after known closing date',[entry[0] for entry in conn.execute('SELECT job_id FROM connector_closed').fetchall()] == [base['job_id']])
            fake,visits = fake_feed(); capture = io.StringIO()
            with contextlib.redirect_stdout(capture):
                first,a = execute_list(fake,conn,path,pages=1)
                second,b = execute_list(fake,conn,path)
            check('resume checkpoint and cumulative count',first == second == 0 and visits == [1,2,3] and b['cumulative'] == 3 and b['complete'] and 'collected 3 of 3' in capture.getvalue())
            ids_path = os.path.join(tmp,'ids.txt')
            with open(ids_path,'w',encoding='utf-8') as f: f.write('103898\njobsgopublic:103899\n')
            check('IDs file uses numeric saved-list IDs',read_ids(ids_path) == ['jobsgopublic:103898','jobsgopublic:103899'])
            detail_calls = []
            def fake_detail(url,method='GET',data=None):
                detail_calls.append(url); return synthetic_card_detail()
            with contextlib.redirect_stdout(io.StringIO()): status,detail_stats = execute_details(fake_detail,conn,path,ids=['jobsgopublic:103898'],limit=1)
            check('bounded details use the previously saved URL',status == 0 and detail_calls == [row['job_url']] and detail_stats['rows']['jobsgopublic:103898']['description'] == 'Fixture description')
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute_details(fake,conn,path,ids=['jobsgopublic:999999'])
            check('details require previously collected URLs',status == 1)
            if os.path.exists(path): os.remove(path)
            calls = []
            def blocked(url,method='GET',data=None): calls.append(url); raise Blocked('HTTP 403; stopping without retry')
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute_list(blocked,conn,path)
            check('403 exits 2, no retry, CSV retained',status == 2 and len(calls) == 1 and os.path.isfile(path))
            conn.close()
        calls = []
        def fake_open(req,timeout): calls.append((req,timeout)); raise HTTPError(req.full_url,403,'blocked',{},None)
        global _LAST
        _LAST = None
        with patch(__name__+'.urlopen',fake_open):
            try: fetch(BASE+'/jobs')
            except Blocked: pass
            else: raise AssertionError('403 was not blocked')
        check('honest User-Agent, timeout and no retry',len(calls) == 1 and calls[0][0].get_header('User-agent') == UA and calls[0][1] == 30)
        try: fetch(BASE+'/api/gmapi')
        except ValueError: robots = True
        else: robots = False
        check('disallowed API rejected',robots and MIN_DELAY == 2)
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self): return b'<title>Just a moment</title>'
        calls = []; _LAST = None
        def verify(req,timeout): calls.append(req); return Response()
        with patch(__name__+'.urlopen',verify):
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute_list(fetch,None,None)
        check('verification page exits 2 without retry',status == 2 and len(calls) == 1)
        blocked_statuses_ok = True
        for status_code in (403, 429, 503):
            attempts = []
            def blocked_open(req, timeout, status_code=status_code):
                attempts.append(req)
                raise HTTPError(req.full_url, status_code, 'blocked', {}, None)
            _LAST = None
            with patch(__name__+'.urlopen', blocked_open):
                try: fetch(BASE+'/jobs')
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
    print(SIZE_NOTICE,flush=True)
    p = CLIParser(description='Resumable Jobs Go Public list or bounded details crawl.')
    mode = p.add_mutually_exclusive_group(); mode.add_argument('--list',action='store_true'); mode.add_argument('--details',action='store_true')
    p.add_argument('--ids-file',help='UTF-8 file, one previously collected numeric job ID per line')
    p.add_argument('--limit',type=positive_int); p.add_argument('--pages',type=positive_int); p.add_argument('--delay',type=float,default=MIN_DELAY)
    p.add_argument('--demo',action='store_true'); p.add_argument('--selftest',action='store_true'); args = p.parse_args(argv)
    if not math.isfinite(args.delay) or args.delay < MIN_DELAY: p.error('delay must be at least 2 seconds')
    if args.ids_file and not args.details: p.error('--ids-file requires --details')
    if args.details and not args.ids_file and not args.limit and not args.selftest and not args.demo: p.error('--details requires --ids-file or --limit')
    _DELAY = args.delay
    if args.selftest: return selftest()
    if args.demo:
        print('DEMO: fixture data only; no internet requests or persistent database writes.', flush=True)
        if args.details:
            if args.ids_file: print('DEMO: ignoring IDs file and using the embedded card.', flush=True)
            with tempfile.TemporaryDirectory() as tmp:
                conn = common.init_db(os.path.join(tmp,'demo.sqlite'))
                try:
                    row = parse_list_page(CARD_SAMPLE)[0]; save_row(conn,row)
                    def fake_detail(url,method='GET',data=None): return synthetic_card_detail()
                    return execute_details(fake_detail,conn,os.path.join(tmp,'demo.csv'),ids=[row['job_id']],limit=1,demo=True)[0]
                finally: conn.close()
        fake,unused = fake_feed(); return execute_list(fake,None,None,args.limit or 1,args.pages,True)[0]
    try:
        ids = read_ids(args.ids_file) if args.ids_file else None
        conn = common.init_db(DB_FILE)
        try:
            if args.details: return execute_details(fetch,conn,CSV_FILE,ids,args.limit)[0]
            return execute_list(fetch,conn,CSV_FILE,args.limit,args.pages)[0]
        finally: conn.close()
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True); return 1

if __name__ == '__main__': sys.exit(main())
