#!/usr/bin/env python3
"""JobTeaser public job-offer connector. Requires a visible Chrome started on CDP port 9250."""
from __future__ import annotations
import json, re, sys, time, argparse, threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse
from datetime import date
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import common  # noqa
import gov_common as gov  # noqa

SOURCE = 'jobteaser'
BASE = 'https://www.jobteaser.com/en/job-offers'
UNK = common.UNK


JOB_COLUMNS = [
    'job_id','source','title','company','location','duration','salary','start_date',
    'description','posted_date','closing_date','job_url','apply_url','raw_record',
    'first_seen','last_seen','company_logo_url'
]


def migrate_jobs_table(conn):
    """Add the requested columns and keep the user-specified physical column order; preserve all rows."""
    info=conn.execute('PRAGMA table_info(jobs)').fetchall()
    current=[r[1] for r in info]
    if current==JOB_COLUMNS:
        return
    types={r[1]:r[2] for r in info}
    defs=[]
    for name in JOB_COLUMNS:
        typ=types.get(name) or ('TEXT' if name not in ('job_id','source','raw_record') else 'TEXT')
        if name in ('job_id','source','raw_record'):
            defs.append(f'"{name}" TEXT NOT NULL')
        else:
            defs.append(f'"{name}" {typ or "TEXT"}')
    defs.append('PRIMARY KEY (source, job_id)')
    conn.commit()
    conn.execute('BEGIN IMMEDIATE')
    try:
        conn.execute('DROP TABLE IF EXISTS jobs_rebuild')
        conn.execute('CREATE TABLE jobs_rebuild ('+', '.join(defs)+')')
        present=[n for n in JOB_COLUMNS if n in current]
        if present:
            names=', '.join(f'"{n}"' for n in present)
            conn.execute(f'INSERT INTO jobs_rebuild ({names}) SELECT {names} FROM jobs')
        conn.execute('DROP TABLE jobs')
        conn.execute('ALTER TABLE jobs_rebuild RENAME TO jobs')
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def clean(s):
    if not s: return UNK
    return re.sub(r'\s+', ' ', s).strip() or UNK


def job_id_from(url):
    m = re.search(r'/job-offers/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:-|/|$)', url, re.I)
    return m.group(1) if m else None


def get_count(soup):
    # Count is rendered as visible page text (not the number of cards loaded).
    for el in soup.find_all(['h1','h2','p','span']):
        t=el.get_text(' ', strip=True)
        m=re.search(r'([\d,]+)\s+(?:matching\s+)?jobs?\b',t,re.I)
        if m: return int(m.group(1).replace(',',''))
    text=soup.get_text(' ',strip=True)
    m=re.search(r'([\d,]+)\s+jobs?\b',text,re.I)
    return int(m.group(1).replace(',','')) if m else None


def extract_cards(html, current_url):
    soup=BeautifulSoup(html,'html.parser'); found={}
    for a in soup.select('a[href*="/en/job-offers/"]'):
        href=urljoin(current_url,a.get('href',''))
        jid=job_id_from(href)
        if not jid: continue
        card=a
        for _ in range(5):
            if card.parent is None: break
            card=card.parent
            if card.get('data-testid')=='jobad-card': break
        # The site's card wrapper has the stable data-testid seen in the supplied HAR.
        if card.get('data-testid') != 'jobad-card':
            card=a
            for _ in range(4):
                if card.parent is None: break
                card=card.parent
                if len(card.get_text(' ',strip=True))>50: break
        text=card.get_text(' ',strip=True)
        title=clean(a.get_text(' ',strip=True))
        # Title anchor usually lives under a header that also includes the company.
        header=a.find_parent('header')
        company=UNK
        company_node=card.select_one('[data-testid="jobad-card-company-name"]')
        if company_node:
            company=clean(company_node.get_text(' ',strip=True))
        elif header:
            # Fallback: remove the title text from the header as displayed.
            ht=header.get_text(' ',strip=True)
            company=clean(re.sub(r'\s+',' ',ht).replace(re.sub(r'\s+',' ',title),'',1))
        # contract/location teaser are taken from card text, retained as labels.
        rest=text
        if company!='_unknown_': rest=rest.replace(company,' ',1)
        rest=rest.replace(title,' ',1)
        bits=[clean(x) for x in re.split(r'\s{2,}',rest) if clean(x)!='_unknown_']
        # Use DOM text node ordering as a best-effort card metadata source.
        dates=re.findall(r'\b(?:Today|Yesterday|\d+\s+(?:minutes?|hours?|days?|weeks?)\s+ago|\d{1,2}\s+\w+\s+\d{4})\b',text,re.I)
        found[jid]={'job_id':jid,'title':title,'company':company,'location':UNK,'salary':UNK,
                    'description':UNK,'posted_date':UNK,'closing_date':UNK,'job_url':href,'apply_url':UNK,
                    'raw_record':{'job_types':[],'sectors':[],'contract':UNK,'country':UNK,
                                  'deadline_text':UNK,'listing_text':text}}
        # Extract useful labels without inventing values.
        if header:
            parent=header.parent
            for item in parent.select('p,span'):
                v=clean(item.get_text(' ',strip=True))
                if v in (title,company) or v=='_unknown_': continue
                if re.search(r'internship|full time|part time|apprentice|graduate|fixed term|permanent',v,re.I):
                    found[jid]['raw_record']['job_types'].append(v)
                    found[jid]['raw_record']['contract']=v
                if re.search(r',\s*[A-Z][A-Za-z .-]+$',v) or re.search(r'\([^)]{2,}\)$',v):
                    found[jid]['location']=v
                    cm=re.search(r',\s*([^,]+)$',v)
                    if cm: found[jid]['raw_record']['country']=clean(cm.group(1))
        if dates: found[jid]['posted_date']=gov.iso(dates[-1])
    return soup, list(found.values())


def challenge_present(page):
    """Return 'blocked', 'challenge', or None for a visible anti-bot interstitial."""
    try:
        title = page.title().lower()
    except Exception:
        return None
    if "attention required" in title or "security checkup" in title:
        return "blocked"
    if "just a moment" in title or "verify you are human" in title:
        return "challenge"
    try:
        if page.locator("iframe[src*='challenges.cloudflare.com']").count() > 0:
            return "challenge"
    except Exception:
        pass
    return None


def try_click(page):
    """One attempt at the Turnstile checkbox. Returns True if a click was dispatched."""
    try:
        # The checkbox sits in a closed shadow root inside the iframe, so Playwright can't select it.
        # Use the iframe element itself and click where the checkbox is drawn (~28px from its left edge).
        # On full-page checks the iframe is inside a closed shadow root (CSS selectors can't see it), but it is
        # still in page.frames, and frame_element() reaches the iframe through the browser itself.
        box = None
        for _ in range(8):
            for fr in page.frames:
                if "challenges.cloudflare.com" in fr.url:
                    try:
                        b = fr.frame_element().bounding_box()
                    except Exception:
                        continue
                    if b and b["width"] >= 100 and b["height"] >= 30:   # not the tiny hidden stage
                        box = b
            if box:
                break
            page.wait_for_timeout(1000)
        if not box:
            print("  (debug) frames seen: " + ", ".join(f.url[:60] for f in page.frames), flush=True)
            return False
        page.wait_for_timeout(1500)   # let the widget finish drawing before we click
        box = fr.frame_element().bounding_box() or box
        # The default tab is 720px tall; if the widget sits at the bottom edge a click can land outside the page and be ignored.
        vp = page.viewport_size or {"width": 1280, "height": 720}
        if box["y"] + box["height"] > vp["height"] - 40:
            page.set_viewport_size({"width": vp["width"], "height": int(box["y"] + box["height"] + 150)})
            page.wait_for_timeout(1000)
            box = fr.frame_element().bounding_box() or box

        x = box["x"] + 21 + random.gauss(0, 1.5)
        y = box["y"] + box["height"] / 2 + random.gauss(0, 1.5)
        print(f"  (debug) iframe box {box['width']:.0f}x{box['height']:.0f} at ({box['x']:.0f},{box['y']:.0f}); clicking ({x:.0f},{y:.0f})", flush=True)
        
        # --- Approach path (human mouse movement) ---
        angle = random.uniform(0, 2 * math.pi)
        dist = random.uniform(120, 250)
        sx, sy = x + dist * math.cos(angle), y + dist * math.sin(angle)
        mx = (sx + x) / 2 + random.uniform(-30, 30)
        my = (sy + y) / 2 + random.uniform(-30, 30)
        
        for i in range(1, 26):
            t = i / 25
            e = 3 * t * t - 2 * t * t * t
            page.mouse.move((1 - e) ** 2 * sx + 2 * (1 - e) * e * mx + e * e * x,
                            (1 - e) ** 2 * sy + 2 * (1 - e) * e * my + e * e * y)
            page.wait_for_timeout(random.randint(8, 16))
            
        page.wait_for_timeout(int(random.lognormvariate(math.log(0.18), 0.4) * 1000))
        page.mouse.click(x, y)
        return True
    except Exception:
        # If the 8 seconds pass and the box never appears, fail gracefully
        return False


def wait_check(page, auto_click=False):
    """Block while a browser check is showing."""
    waited = 0
    tries = 0
    clicks = 0
    while True:
        kind = challenge_present(page)
        if kind is None:
            return
        if kind == "blocked":
            print("Site says 'Attention Required': you are blocked. Stopping.", file=sys.stderr)
            raise SystemExit(2)
            
        if auto_click:
            success = try_click(page)
            if success:
                print("Browser check detected: clicked the box; waiting...", flush=True)
                # Wait 5 seconds to see if the challenge resolves
                time.sleep(5)
                if challenge_present(page) is None:
                    return # It passed!
                else:
                    clicks += 1
                    if clicks >= 3:
                        print("Click didn't work 3 times. Switching to manual.", flush=True)
                        auto_click = False
                    else:
                        print(f"Click didn't work (widget may still be loading). Trying again ({clicks}/3)...", flush=True)
                        time.sleep(4)   # give a slow widget time to finish loading
                        continue
            else:
                tries += 1
                if tries >= 3:
                    print("Could not find the box to click. Switching to manual.", flush=True)
                    auto_click = False
                else:
                    print("Browser check detected, but box not ready. Retrying...", flush=True)
                    time.sleep(2)
                    continue
                
        if not auto_click and waited % 20 == 0:
            print("The site is showing a browser check: please pass it in the Chrome window.", flush=True)
            
        time.sleep(2)
        waited += 2
        if waited > 900:
            print("Gave up waiting for the browser check (15 minutes).", file=sys.stderr)
            raise SystemExit(2)


def parse_detail(html, job):
    soup=BeautifulSoup(html,'html.parser')
    main=soup.select_one('main')
    if not main: return job
    # Detail page uses an article for the full plain-text description.
    article=soup.select_one('article[class*="Description"], article[data-testid*="description"], article')
    if article:
        job['description']=gov.html_to_text(str(article))
    texts=[x.get_text(' ',strip=True) for x in main.select('h1,h2,h3,p,li,span,div')]
    full=main.get_text('\n',strip=True)
    if job['title']==UNK:
        h=main.find(['h1','h2']); job['title']=clean(h.get_text(' ',strip=True)) if h else UNK
    for lab,key in [('Published on','posted_date'),('Application deadline','closing_date'),('Salary','salary')]:
        m=re.search(re.escape(lab)+r'\s*[:\n]?\s*([^\n]+)',full,re.I)
        if m:
            val=clean(m.group(1))
            if key.endswith('_date'):
                if key=='closing_date': job['raw_record']['deadline_text']=val
                job[key]=gov.iso(val)
            else: job[key]=val
    # Capture explicit detail-page facts, preserving the site's wording in raw_record.
    m=re.search(r'Start date\s*\n?\s*([^\n]+)',full,re.I)
    if m: job['raw_record']['start_date']=clean(m.group(1))
    m=re.search(r'Location\s*\n?\s*([^\n]+)',full,re.I)
    if m: job['location']=clean(m.group(1))
    m=re.search(r'Contract\s*\n?\s*([^\n]+)',full,re.I)
    if m:
        contract=clean(m.group(1)); job['raw_record']['contract']=contract
        job['raw_record']['duration']=contract
        job['raw_record']['job_types']=[contract]
    # Retain the richer duration/type label shown beside the title (e.g. Internship 4 to 6 months).
    m=re.search(r'((?:Internship|Fixed[- ]term Position|Full time position|Part time position|Apprenticeship)(?:\s+\d+\s+to\s+\d+\s+months?)?)',full,re.I)
    if m:
        label=clean(m.group(1))
        job['raw_record']['duration']=label
        job['raw_record']['contract']=label
        job['raw_record']['job_types']=[label]
    # Find the employer logo rather than JobTeaser's own brand or company cover images.
    for img in soup.find_all('img'):
        alt=clean(img.get('alt',''))
        src=img.get('src') or ''
        if re.search(r'logo$',alt,re.I) and src and 'jobteaser' not in alt.lower():
            job['raw_record']['company_logo_url']=urljoin(job['job_url'],src)
            break
    # Apply button/link: keep actual employer URL when the page exposes one.
    for a in soup.select('a[href]'):
        label=clean(a.get_text(' ',strip=True))
        href=urljoin(job['job_url'],a.get('href',''))
        if re.search(r'apply|application|company website',label,re.I) and href!=job['job_url']:
            job['apply_url']=href; break
    # Country is explicitly present in a location label when the page supplies it.
    if job.get('location') not in (None, UNK):
        cm=re.search(r'\(([^()]+)\)\s*$',job['location'])
        if cm: job['raw_record']['country']=cm.group(1)
    # JobTeaser detail HTML embeds canonical id and often structured labels; retain page facts.
    job['raw_record']['detail_text']=full[:25000]
    return job


APPLY_STUB="""() => { window.__openedUrl = null; window.open = (u) => { window.__openedUrl = String(u); return null; }; }"""

def capture_apply_url(page, job):
    """Capture the employer destination from a direct link, popup, or same-tab redirect."""
    def external(url):
        try:
            host=urlparse(url).netloc.lower()
            return bool(host and host not in ('www.jobteaser.com','jobteaser.com')
                        and not host.endswith('.jobteaser.com') and url not in ('about:blank',''))
        except Exception:
            return False

    # Prefer a direct employer link when the page exposes one.
    for a in page.locator('a[href]').all():
        try:
            label=clean(a.inner_text(timeout=300))
            href=a.get_attribute('href') or ''
            target=urljoin(job['job_url'],href)
            if re.search(r'apply|application|company website',label,re.I) and external(target):
                return target
        except Exception:
            pass

    # The Apply button calls window.open(<JobTeaser apply endpoint>, "_blank", "noopener").
    # Record that call in this tab only, so parallel tabs cannot pick up each other's pages.
    # The button can exist before its handler is attached, so an early click does nothing: retry.
    before=page.url
    try:
        button=page.locator('[data-testid*="apply_external_candidacy"]').first
        if button.count():
            page.evaluate(APPLY_STUB)
            opened=None
            for _ in range(8):
                try: button.click(timeout=2000)
                except Exception: pass
                for _ in range(8):
                    page.wait_for_timeout(200)
                    opened=page.evaluate("window.__openedUrl")
                    if opened: break
                if opened: break
            if not opened:
                print(f"  No Apply link opened for {job['job_id']} after 8 clicks", flush=True)
            else:
                # The endpoint redirects to the employer page; follow it with this browser's session.
                final=page.context.request.get(urljoin(job['job_url'],opened),timeout=30000).url
                if external(final): return final
                print(f"  Apply endpoint did not lead to an employer page for {job['job_id']}", flush=True)
            # Same-tab redirect fallback; stop as soon as its destination URL appears.
            deadline=time.monotonic()+2.5
            while time.monotonic()<deadline:
                current=page.url
                if current!=before and external(current):
                    return current
                page.wait_for_timeout(200)
    except Exception as e:
        print(f"  Could not resolve employer Apply destination for {job['job_id']}: {e}", flush=True)
    return None


def update_extra_columns(conn, job, old=None):
    """Persist extra fields in dedicated columns, preserving stored non-unknowns."""
    raw=job.get('raw_record') if isinstance(job.get('raw_record'),dict) else {}
    values={}
    for col in ('duration','start_date','company_logo_url'):
        value=raw.get(col, UNK)
        if value in (None,'',UNK) and old:
            value=old.get(col, UNK)
            if value in (None,'',UNK):
                try:
                    previous=json.loads(old.get('raw_record') or '{}').get(col,UNK)
                except Exception:
                    previous=UNK
                value=previous
        values[col]=value if value not in (None,'') else UNK
    conn.execute('UPDATE jobs SET duration=?, start_date=?, company_logo_url=? WHERE source=? AND job_id=?',
                 (values['duration'],values['start_date'],values['company_logo_url'],SOURCE,str(job['job_id'])))
    conn.commit()


class Pacer:
    """Spaces requests at least `interval` seconds apart across all threads (the --delay rule)."""
    def __init__(self, interval):
        self.interval=max(0.0,interval); self.lock=threading.Lock(); self.next_slot=0.0
    def wait(self):
        with self.lock:
            now=time.monotonic(); slot=max(now,self.next_slot); self.next_slot=slot+self.interval
        if slot>now: time.sleep(slot-now)


_worker=threading.local()

def worker_context(cdp):
    """Sync Playwright is bound to the thread that started it, so each worker thread connects its own."""
    if not hasattr(_worker,'context'):
        from playwright.sync_api import sync_playwright
        _worker.pw=sync_playwright().start()
        browser=_worker.pw.chromium.connect_over_cdp(cdp)
        _worker.context=browser.contexts[0] if browser.contexts else browser.new_context()
    return _worker.context

def fetch_detail(job, cdp, pacer):
    """Open one job page in its own tab (runs in a worker thread). Fills in the same job dict."""
    context=worker_context(cdp)
    pacer.wait()
    detail=context.new_page()
    try:
        resp=detail.goto(job['job_url'],wait_until='domcontentloaded',timeout=90000)
        if resp and resp.status in (401,403,429): raise gov.Blocked(f'Job page returned HTTP {resp.status}')
        wait_check(detail)
        detail.wait_for_timeout(500); job=parse_detail(detail.content(),job)
        found=capture_apply_url(detail,job)
        if found: job['apply_url']=found
    finally:
        detail.close()
    return job


def main():
    p=gov.base_args('JobTeaser public job offers scraper',1.0,1.0)
    p.add_argument('--details',action='store_true',help='fetch detail pages for new jobs and stored jobs missing descriptions')
    p.add_argument('--cdp',default='http://127.0.0.1:9250',help='Chrome DevTools endpoint')
    p.add_argument('--workers',type=int,default=1,help='job pages open at once in Chrome (default 1). --delay is still the gap between all requests.')
    args=p.parse_args()
    folder=Path(__file__).resolve().parent
    run=gov.Run(SOURCE,'JobTeaser',folder,'jobteaser.sqlite','jobteaser_jobs.csv',args)
    pacer=Pacer(args.delay)
    pool=ThreadPoolExecutor(max_workers=max(1,args.workers))
    try:
        migrate_jobs_table(run.conn)
        from playwright.sync_api import sync_playwright
        pw=sync_playwright().start()
        browser=pw.chromium.connect_over_cdp(args.cdp)
        context=browser.contexts[0] if browser.contexts else browser.new_context()
        page=context.pages[0] if context.pages else context.new_page()
        start=page.url if '/en/job-offers' in page.url else BASE
        # Preserve active filter query parameters selected in the browser, but start at page 1.
        u=urlparse(start); q=parse_qs(u.query); q.pop('page',None); q.pop('_rsc',None)
        base=urlunparse((u.scheme,u.netloc,u.path,'',urlencode([(k,vv) for k,vs in q.items() for vv in vs]),'')) if q else BASE
        known_count=None; seen=set(); page_no=1; complete=False; failed=False
        while True:
            url=base
            if page_no>1:
                pacer.wait()
                pu=urlparse(base); qs=parse_qs(pu.query); qs['page']=[str(page_no)]
                url=urlunparse((pu.scheme,pu.netloc,pu.path,'',urlencode([(k,vv) for k,vs in qs.items() for vv in vs]),''))
            resp=page.goto(url,wait_until='domcontentloaded',timeout=90000)
            wait_check(page)
            if resp and resp.status in (401,403,429): raise gov.Blocked(f'Chrome page returned HTTP {resp.status}')
            page.wait_for_timeout(1200)
            soup,jobs=extract_cards(page.content(),page.url)
            if known_count is None:
                known_count=get_count(soup)
                if known_count is None: raise RuntimeError('Could not read the visible site job count; refusing to mark complete.')
                run.total(known_count)
            if not jobs: raise RuntimeError(f'No job cards found on page {page_no}; layout may have changed.')
            new_ids=0; todo=[]
            for job in jobs:
                jid=job['job_id']
                if jid in seen: continue
                seen.add(jid); new_ids+=1; run.listed(jid)
                old=run.conn.execute('SELECT * FROM jobs WHERE source=? AND job_id=?',(SOURCE,jid)).fetchone()
                isknown=old is not None
                if old:
                    cols=[d[0] for d in run.conn.execute('SELECT * FROM jobs LIMIT 0').description]
                    old=dict(zip(cols,old))
                    try: oldraw=json.loads(old.get('raw_record') or '{}')
                    except Exception: oldraw={}
                    job['closing_date']=job['closing_date'] if job['closing_date']!=UNK else old['closing_date']
                    # Listing has title/company only; preserve old useful fields.
                    for k in ('title','company','location','salary','posted_date','description','apply_url','job_url'):
                        if job.get(k,UNK)==UNK: job[k]=old.get(k,UNK)
                    job['raw_record']={**oldraw,**job['raw_record']}
                needs_detail=(not isknown or old.get('description',UNK)==UNK or args.force) if old else True
                if needs_detail:
                    todo.append((job,old,isknown))
                else:
                    # Refresh only listing fields while retaining every stored non-unknown field.
                    run.save(job,refresh=True)
                    update_extra_columns(run.conn,job,old)
                if args.limit and len(seen)>=args.limit: break
            # Job pages for this listing page run in the worker tabs; the main thread alone writes to the database.
            if todo:
                futures={pool.submit(fetch_detail,job,args.cdp,pacer):(job,old,isknown) for job,old,isknown in todo}
                try:
                    for fut in as_completed(futures):
                        job,old,isknown=futures[fut]
                        try:
                            fut.result()
                        except gov.Blocked:
                            raise
                        except Exception as e:
                            run.fail(job['job_id'],e); failed=True
                        run.save(job,refresh=isknown)
                        update_extra_columns(run.conn,job,old if isknown else None)
                finally:
                    for f in futures: f.cancel()
            if args.limit and len(seen)>=args.limit: break
            if len(seen)>=known_count:
                complete=True; break
            if new_ids==0: raise RuntimeError(f'Pagination stopped making progress at page {page_no}; {len(seen)}/{known_count} listed.')
            page_no+=1
            if page_no>5000: raise RuntimeError('Safety stop: page count exceeded 5000.')
        # A run is complete only if full site count was actually traversed without limit/failures.
        complete=bool(complete and not args.limit and len(seen)>=known_count and not failed)
        code=run.finish(complete=complete,note=('Pagination may be capped by JobTeaser; run is incomplete.' if not complete else 'All listing pages traversed.'))
        return 1 if args.limit and code==0 else code
    except gov.Blocked as e:
        print('BLOCKED:',e,flush=True)
        return run.finish(complete=False,blocked=True,note='Security check blocked the session. Complete the challenge in visible Chrome and retry.')
    except Exception as e:
        run.fail('run',e)
        return run.finish(complete=False,note=f'Incomplete: {type(e).__name__}: {e}')
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

if __name__=='__main__': raise SystemExit(main())
