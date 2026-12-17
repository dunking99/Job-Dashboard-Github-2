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

SOURCE = 'jobsac'
BASE = 'https://www.jobs.ac.uk'
KEYWORDS = ['policy','economics','public affairs','politics','government','research assistant','analyst','finance','regulation']
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE,'jobsac.sqlite')
CSV_FILE = os.path.join(HERE,'jobsac_jobs.csv')
UA = 'PersonalJobFinder/1.0 (personal use)'
MIN_DELAY = 1.0
_DELAY = MIN_DELAY
_LAST = None
KEYS = {'job_id','source','title','company','location','salary','description','posted_date','closing_date','job_url','apply_url','raw_record'}
CARD_SAMPLE = '''<div class="j-search-result__result ie-border-left" data-advert-id="1090317">
 <div class="j-search-result__text">
  <a href="/job/DTF127/quality-and-policy-manager"> Quality and Policy Manager </a>
  <div class="j-search-result__department"> Education &amp; Student Outcomes </div>
  <div class="j-search-result__employer"> <b>University of Cambridge</b> </div>
  <div>Location: Cambridge </div>
  <div class="j-search-result__info"> <strong>Salary: </strong> £35,608 to £46,049 </div>
  <div> <strong>Date Placed: </strong>08 Oct </div>
 </div>
 <div class="j-search-result__date-logos"><div class="j-search-result__date"><span class="j-search-result__date-span j-search-result__date">Closes</span> <span class="j-search-result__date-span j-search-result__date--blue ">13 Nov</span></div></div>
</div>'''
DETAIL_SAMPLE = '''<script type="application/ld+json">{"@type":"JobPosting","title":"Quality and Policy Manager","datePosted":"2026-10-08T00:00:00+00:00","validThrough":"2026-11-13T00:00:00+00:00","employmentType":"Full Time,Permanent","hiringOrganization":{"name":"University of Cambridge","department":{"name":"Education & Student Outcomes"}},"jobLocation":[{"address":{"addressLocality":"Cambridge","addressRegion":"England","addressCountry":"United Kingdom"}}],"baseSalary":{"value":{"unitText":"YEAR","minValue":"35608.00","maxValue":"46049.00"}},"description":"<p></p><p><strong>The Education Quality and Policy Office (EQPO) seeks a dedicated individual to join o...</strong></p>"}</script>'''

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
        value = common.money(low,None if low is not None and low == high else high) or common.UNK
        suffix = {'YEAR':'','HOUR':' per hour','DAY':' per day','MONTH':' per month','WEEK':' per week'}.get(str(unit).upper())
        if suffix is None: raise ValueError('Unknown salary period')
        return value+suffix
    except (TypeError,ValueError) as exc: raise ValueError('Invalid salary or salary period') from exc

def salary_card(value):
    match = re.search(r'£\s*([\d,]+(?:\.\d+)?)\s*(?:(?:-|–|to)\s*£?\s*([\d,]+(?:\.\d+)?))?',value,re.I)
    if not match: return common.UNK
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
    for card in soup.select('.j-search-result__result'):
        link = card.select_one('a[href^="/job/"]')
        if not link: raise ValueError('jobs.ac.uk card has no /job/ link')
        match = re.match(r'^/job/([^/]+)/',link['href'])
        if not match: raise ValueError('jobs.ac.uk job URL has no code')
        url = urljoin(BASE,link['href']); org = card.select_one('.j-search-result__employer'); location = common.UNK
        for div in card.find_all('div'):
            value = div.get_text(' ',strip=True)
            m = re.fullmatch(r'Location:\s*(.*)',value,re.I)
            if m: location = text(m.group(1)); break
        salary_node = card.select_one('.j-search-result__info')
        rows.append({'job_id':SOURCE+':'+match.group(1),'source':SOURCE,'title':text(link.get_text(' ',strip=True)),
                     'company':text(org.get_text(' ',strip=True) if org else ''),'location':location,
                     'salary':salary_card(salary_node.get_text(' ',strip=True) if salary_node else ''),'description':common.UNK,
                     'posted_date':'','closing_date':'','job_url':url,'apply_url':url,
                     'raw_record':json.dumps({'data-advert-id':card.get('data-advert-id',''),'card_html':str(card)},ensure_ascii=False)})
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
        if not isinstance(location,dict): raise ValueError('Invalid jobs.ac.uk jobLocation')
        address = location.get('address') or {}
        place = ', '.join(str(address.get(k) or '').strip() for k in ('addressLocality','addressCountry') if str(address.get(k) or '').strip())
        if place and place not in places: places.append(place)
    if places: row['location'] = '; '.join(places)
    salary = (data.get('baseSalary') or {}).get('value') or {}
    if isinstance(salary,dict) and (salary.get('minValue') not in (None,'') or salary.get('maxValue') not in (None,'')):
        row['salary'] = salary_pair(salary.get('minValue'),salary.get('maxValue'),salary.get('unitText') or 'YEAR')
    row['posted_date'] = iso(data.get('datePosted')); row['closing_date'] = iso(data.get('validThrough'))
    row['description'] = plain_html(data.get('description') or '') or common.UNK
    return row

def page_info(html):
    match = re.search(r'\bPage\s+(\d+)\s+of\s+(\d+)\b',BeautifulSoup(html,'html.parser').get_text(' ',strip=True),re.I)
    return (int(match.group(1)),int(match.group(2))) if match else None

def fetch(url,method='GET',data=None):
    global _LAST
    parsed = parse_url(url)
    if parsed.scheme != 'https' or parsed.hostname != 'www.jobs.ac.uk': raise ValueError('URL is outside the documented jobsac host')
    if parsed.path.startswith('/job/feedback/') or parsed.path.startswith('/enhanced/fp/') or not (parsed.path.startswith('/search/') or parsed.path.startswith('/job/')): raise ValueError('URL is outside permitted jobs.ac.uk paths')
    if method != 'GET' or data is not None: raise ValueError('jobs.ac.uk uses GET only')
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

def execute(keywords,fetch_fn,conn,csv_path,limit=None,pages=None,demo=False):
    stats = {'rows':{},'new':set(),'searches':{}}; code = 0
    try:
        print('WARNING: keyword searches may omit jobs; the whole-site total is unknown.',flush=True)
        for keyword in keywords:
            if limit is not None and len(stats['rows']) >= limit: break
            search = {'read':0,'total':None}; stats['searches'][keyword] = search; page = 1
            while True:
                query = urlencode({'keywords':keyword,'sortOrder':0,'pageSize':25,'startIndex':1+(page-1)*25})
                html = fetch_fn(BASE+'/search/?'+query); search['read'] += 1
                info = page_info(html)
                if info is None: raise ValueError('jobs.ac.uk page is missing Page N of M')
                shown,total = info
                if shown != page: raise ValueError('jobs.ac.uk returned an unexpected page number')
                if search['total'] is not None and search['total'] != total: print(f'WARNING: {keyword}: shown page total changed from {search["total"]} to {total} during the search.',flush=True)
                search['total'] = total
                if total >= 100 and page == 1: print(f'WARNING: {keyword}: 100-page cap may hide results.',flush=True)
                rows = parse_list_page(html); new = 0; omitted = False
                for row in rows:
                    if row['job_id'] in stats['rows']: continue
                    if limit is not None and len(stats['rows']) >= limit: omitted = True; break
                    if not conn or not common.is_known(conn,SOURCE,row['job_id']): stats['new'].add(row['job_id']); new += 1
                    row = save_row(conn,row) if conn else row; stats['rows'][row['job_id']] = row
                    try:
                        row = parse_job_page(fetch_fn(row['job_url']),row); stats['streak'] = 0
                    except ValueError as exc:
                        if not any(k in str(exc) for k in ('redirect not followed','JSON-LD','ld+json')): raise
                        stats['streak'] = stats.get('streak',0)+1; print('SKIPPED detail ('+str(exc)+'): '+row['job_url'],flush=True)
                        if stats['streak'] >= 3: raise ValueError('3 detail pages in a row failed ('+str(exc)+'); stopping')
                    row = save_row(conn,row) if conn else row; stats['rows'][row['job_id']] = row
                    if demo: print(json.dumps(row,ensure_ascii=False),flush=True)
                print(f'[{page}/{total}] {keyword} page {page}: {len(rows)} jobs, {new} new',flush=True)
                if not rows and page < total: print('WARNING: empty page before shown total; search is incomplete.',flush=True)
                if not rows or page >= total or omitted or (limit is not None and len(stats['rows']) >= limit) or (pages is not None and search['read'] >= pages): break
                page += 1
            print(f"{keyword}: pages = {search['read']} of {search['total']}",flush=True)
            if search['read'] < search['total']: print('WARNING: fewer pages read than shown total.',flush=True)
    except Blocked as exc:
        print('BLOCKED: '+str(exc),flush=True); code = 2
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True); code = 1
    finally:
        if conn:
            try: mark_expired(conn)
            except Exception as exc:
                print('ERROR updating closure status: '+str(exc),flush=True)
                if code != 2: code = 1
            try: common.export_csv(conn,SOURCE,csv_path)
            except Exception as exc:
                print('ERROR writing CSV: '+str(exc),flush=True)
                if code != 2: code = 1
        descriptions = sum(r['description'] != common.UNK for r in stats['rows'].values())
        print(f"Summary: {len(stats['rows'])} jobs collected, {len(stats['new'])} new, {descriptions} with descriptions",flush=True)
    return code,stats

def fake_feed(total_pages=2):
    visits = []
    def fake(url,method='GET',data=None):
        if '/search/?' in url:
            query = parse_qs(urlparse(url).query); start = int(query['startIndex'][0]); visits.append(start)
            codes = {1:['DTF127','DTF128'],26:['DTF127','DTF129']}.get(start,[])
            cards = ''.join(CARD_SAMPLE.replace('DTF127',code) for code in codes)
            return f'Page {(start-1)//25+1} of {total_pages} '+cards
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
        expected = {'job_id':'jobsac:DTF127','title':'Quality and Policy Manager','company':'University of Cambridge','location':'Cambridge, United Kingdom','salary':'£35,608 - £46,049','posted_date':'2026-10-08','closing_date':'2026-11-13','job_url':'https://www.jobs.ac.uk/job/DTF127/quality-and-policy-manager'}
        check('card and detail fixture expected fields',all(detail[k] == v for k,v in expected.items()) and detail['apply_url'] == expected['job_url'])
        check('yearless card dates not guessed',row['posted_date'] == '' and row['closing_date'] == '')
        check('card advert id retained in raw JSON',json.loads(row['raw_record'])['data-advert-id'] == '1090317')
        check('card salary and entity decoding',row['salary'] == '£35,608 - £46,049' and 'Education & Student Outcomes' in BeautifulSoup(CARD_SAMPLE,'html.parser').get_text())
        check('detail description HTML stripped',detail['description'] == 'The Education Quality and Policy Office (EQPO) seeks a dedicated individual to join o...')
        data = jsonld_job(DETAIL_SAMPLE); data['jobLocation'] = [{'address':{'addressLocality':'London','addressCountry':'United Kingdom'}},{'address':{'addressLocality':'London','addressCountry':'United Kingdom'}},{'address':{'addressLocality':'Cambridge','addressCountry':'United Kingdom'}}]
        edge = parse_job_page('<script type="application/ld+json">'+json.dumps(data)+'</script>',row)
        check('several locations deduplicated with semicolons',edge['location'] == 'London, United Kingdom; Cambridge, United Kingdom')
        check('empty salary and invalid dates',salary_card('Salary:') == common.UNK and iso('08 Oct') == '' and salary_pair(None,None) == common.UNK)
        def contract(r):
            return set(r) == KEYS and all(v is not None for v in r.values()) and r['source'] == SOURCE and r['job_id'].startswith('jobsac:') and all(not r[k] or iso(r[k]) == r[k] for k in ('posted_date','closing_date')) and isinstance(json.loads(r['raw_record']),dict) and all(r[k] != '' for k in ('title','company','location','salary','description','job_url','apply_url'))
        check('12-key contract for all fixtures',all(contract(r) for r in (row,detail,edge)))
        fake,visits = fake_feed(); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute(['policy'],fake,None,None)
        check('1-based paging and cross-page deduplication',status == 0 and len(stats['rows']) == 3 and visits == [1,26] and 'pages = 2 of 2' in capture.getvalue() and all(contract(r) for r in stats['rows'].values()))
        fake,visits = fake_feed(); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute(['policy','finance'],fake,None,None)
        check('deduplication across keyword searches',status == 0 and len(stats['rows']) == 3 and visits == [1,26,1,26])
        fake,visits = fake_feed(100); capture = io.StringIO()
        with contextlib.redirect_stdout(capture): status,stats = execute(['policy'],fake,None,None,pages=1)
        check('100-page cap and partial-page warnings',status == 0 and '100-page cap' in capture.getvalue() and 'fewer pages read' in capture.getvalue())
        with tempfile.TemporaryDirectory() as tmp:
            conn = common.init_db(os.path.join(tmp,'test.sqlite')); path = os.path.join(tmp,'test.csv')
            save_row(conn,detail); save_row(conn,row)
            stored = conn.execute('SELECT description FROM jobs WHERE source=? AND job_id=?',(SOURCE,row['job_id'])).fetchone()[0]
            check('upsert and description preservation',conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0] == 1 and stored == detail['description'])
            common.export_csv(conn,SOURCE,path)
            with open(path,encoding='utf-8-sig',newline='') as f: reader = csv.DictReader(f); cols = reader.fieldnames; exported = list(reader)
            check('CSV columns and row count',cols == list(common.CSV_COLUMNS) and len(exported) == 1)
            save_row(conn,detail); mark_expired(conn,'2026-11-14')
            check('closed only after known closing date',[entry[0] for entry in conn.execute('SELECT job_id FROM connector_closed').fetchall()] == [row['job_id']])
            if os.path.exists(path): os.remove(path)
            calls = []
            def blocked(url,method='GET',data=None): calls.append(url); raise Blocked('HTTP 403; stopping without retry')
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute(['policy'],blocked,conn,path)
            check('403 exits 2, no retry, CSV retained',status == 2 and len(calls) == 1 and os.path.isfile(path))
            conn.close()
        calls = []
        def fake_open(req,timeout): calls.append((req,timeout)); raise HTTPError(req.full_url,403,'blocked',{},None)
        global _LAST
        _LAST = None
        with patch(__name__+'.urlopen',fake_open):
            try: fetch(BASE+'/search/')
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
            with contextlib.redirect_stdout(io.StringIO()): status,unused = execute(['policy'],fetch,None,None)
        check('verification page exits 2 without retry',status == 2 and len(calls) == 1)
        blocked_statuses_ok = True
        for status_code in (403, 429, 503):
            attempts = []
            def blocked_open(req, timeout, status_code=status_code):
                attempts.append(req)
                raise HTTPError(req.full_url, status_code, 'blocked', {}, None)
            _LAST = None
            with patch(__name__+'.urlopen', blocked_open):
                try: fetch(BASE+'/search/')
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
    p = CLIParser(description='Search jobs.ac.uk using the supplied keywords.')
    p.add_argument('--keyword',help='Search only this keyword instead of the nine defaults')
    p.add_argument('--limit',type=positive_int); p.add_argument('--pages',type=positive_int,help='Maximum list pages per keyword')
    p.add_argument('--delay',type=float,default=MIN_DELAY); p.add_argument('--demo',action='store_true'); p.add_argument('--selftest',action='store_true'); args = p.parse_args(argv)
    if not math.isfinite(args.delay) or args.delay < MIN_DELAY: p.error('delay must be at least 1 second')
    _DELAY = args.delay
    if args.selftest: return selftest()
    if args.demo:
        print('DEMO: fixture data only; no internet requests or database writes.', flush=True)
        fake,unused = fake_feed(); return execute(['policy'],fake,None,None,args.limit or 1,args.pages,True)[0]
    try:
        conn = common.init_db(DB_FILE)
        try: return execute([args.keyword] if args.keyword is not None else KEYWORDS,fetch,conn,CSV_FILE,args.limit,args.pages)[0]
        finally: conn.close()
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True); return 1

if __name__ == '__main__': sys.exit(main())
