#!/usr/bin/env python3
"""Read-only job application wording collector. Python standard library only."""
import argparse, csv, html, json, re, sqlite3, sys, time
from collections import OrderedDict
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlparse, parse_qs, urlunparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from export import export

UA = {"User-Agent": "PersonalJobFinder/1.0"}
TIMEOUT = 30

class Blocked(Exception):
    def __init__(self,message,host=None): super().__init__(message); self.host=host
class Gone(Exception): pass
class Unavailable(Exception): pass

def portal_for(url):
    u=urlparse(url); h=u.netloc.lower()
    if 'greenhouse' in h or 'gh_jid' in u.query or 'gh_jid' in u.path:
        return 'Greenhouse EU' if 'eu.greenhouse' in h else 'Greenhouse'
    if 'ashbyhq.com' in h: return 'Ashby'
    if 'lever.co' in h: return 'Lever'
    if 'myworkdayjobs.com' in h or 'workday' in h: return 'Workday'
    if 'smartrecruiters.com' in h: return 'SmartRecruiters'
    if 'workable.com' in h: return 'Workable'
    return 'Other'

def request_hosts(url):
    portal=portal_for(url); u=urlparse(url); host=u.netloc.lower()
    if portal.startswith('Greenhouse'): return {'boards-api.greenhouse.io',host}
    if portal=='Ashby': return {'jobs.ashbyhq.com'}
    if portal=='Lever': return {host}
    if portal=='Workable': return {'jobs.workable.com' if host=='jobs.workable.com' else 'apply.workable.com'}
    return {host}

def _read(req):
    try:
        with urlopen(req, timeout=TIMEOUT) as r:
            return r.geturl(), r.read().decode('utf-8','replace'), r.headers.get('Content-Type','')
    except HTTPError as e:
        if e.code in (401,403,429,451): raise Blocked(f'HTTP {e.code}',urlparse(req.full_url).netloc.lower())
        if e.code in (404,410): raise Gone(f'HTTP {e.code}')
        raise Unavailable(f'HTTP {e.code}')
    except URLError as e: raise Unavailable(str(e.reason))

def get(url, accept='*/*'):
    return _read(Request(url,headers={**UA,'Accept':accept}))

def get_json(url):
    final,body,ct=get(url,'application/json')
    try: return final,json.loads(body),ct
    except Exception: raise Unavailable('response was not JSON')

def post_readonly_json(url, payload):
    # Used only for Ashby's documented-as-read ApiJobPosting GraphQL query; never for mutations.
    data=json.dumps(payload,separators=(',',':')).encode('utf-8')
    req=Request(url,data=data,headers={**UA,'Accept':'application/json','Content-Type':'application/json'},method='POST')
    final,body,ct=_read(req)
    try: return final,json.loads(body),ct
    except Exception: raise Unavailable('read-only GraphQL response was not JSON')

def _option_text(v):
    if isinstance(v,dict):
        for k in ('label','text','value','name','title','answer'):
            if v.get(k) is not None: return str(v[k])
        return ''
    return str(v)

def _options(values):
    if not isinstance(values,(list,tuple)): return []
    out=[]
    for x in values:
        s=_option_text(x).strip()
        if s and s not in out: out.append(s)
    return out

def _is_multi(t):
    t=(t or '').lower().replace('-','_')
    return any(x in t for x in ('multi_value_multi_select','multiselect','multi_select','checkbox','check_box','multiple_choice_multi'))

def _append_choice(out, section, field, label, required, opts, typ='choice'):
    opts=_options(opts)
    if not opts: return
    kind='multichoice' if typ=='multichoice' or _is_multi(typ) else 'choice'
    clean_label=' '.join(str(label or '').replace('✱','').split()).strip()
    if not clean_label: clean_label='Field: '+str(field)
    out.append((kind,str(field),clean_label,bool(required),opts,str(section or 'application')))

# ---------------- Greenhouse public question feed ----------------
def gh_parts(url, body=''):
    u=urlparse(url); q=parse_qs(u.query); jid=(q.get('gh_jid') or [None])[0]
    m=re.search(r'/(?:jobs|job)/([0-9]+)',u.path)
    if not jid and m: jid=m.group(1)
    if not jid:
        m=re.search(r'gh_jid(?:=|%3D)(\d+)',url,re.I); jid=m.group(1) if m else None
    if not jid: raise Unavailable('Greenhouse job id not found')
    slug=None
    if 'greenhouse.io' in u.netloc.lower():
        seg=[x for x in u.path.split('/') if x]
        slug=seg[0] if seg and seg[0] not in ('jobs','job') else None
    if not slug:
        m=re.search(r'(?:boards-api\.greenhouse\.io/v1/boards/|(?:job-)?boards(?:\.eu)?\.greenhouse\.io/)([a-z0-9_-]+)',body,re.I)
        if m: slug=m.group(1)
    if not slug:
        m=re.search(r'(?:board_token|boardToken|greenhouse_board|gh_board)["\'\s:=]+([a-z0-9_-]{2,})',body,re.I)
        if m: slug=m.group(1)
    if not slug: raise Unavailable('could not discover Greenhouse board slug on public careers page')
    return slug,jid

def gh_questions(data):
    out=[]
    def parse_question(q, section, fallback=''):
        if not isinstance(q,dict): return
        nested=q.get('questions')
        if isinstance(nested,list):
            for child in nested: parse_question(child,section,q.get('label') or fallback)
            return
        label=(q.get('label') or q.get('question') or q.get('text') or q.get('name') or fallback or '').strip()
        qid=q.get('name') or q.get('id') or q.get('field_id') or q.get('question_id')
        fields=q.get('fields')
        if isinstance(fields,list) and fields:
            for i,f in enumerate(fields):
                if not isinstance(f,dict): continue
                typ=f.get('type') or f.get('input_type') or q.get('type') or ''
                opts=f.get('values') or f.get('options') or f.get('answer_options') or q.get('answer_options') or q.get('options') or q.get('values') or []
                multi=_is_multi(str(typ)) or bool(f.get('multiple') or q.get('multiple'))
                is_choice=bool(opts) or str(typ).lower() in ('select','dropdown','radio','checkbox','multi_value_single_select','multi_value_multi_select','multi_select','multiselect')
                if is_choice:
                    field=f.get('name') or f.get('id') or qid or f'field_{i}'
                    _append_choice(out,section,field,label,q.get('required') or f.get('required'),opts,'multichoice' if multi else 'choice')
            return
        typ=str(q.get('type') or q.get('input_type') or '').lower()
        opts=q.get('answer_options') or q.get('options') or q.get('values') or []
        if not opts and typ in ('boolean','yes_no','yes-no'):
            opts=['Yes','No']
        is_choice=bool(opts) or typ in ('select','dropdown','radio','checkbox','multi_value_single_select','multi_value_multi_select','multi_select','multiselect','boolean','yes_no')
        if is_choice:
            _append_choice(out,section,qid or f'{section}_question_{len(out)+1}',label,q.get('required'),opts,'multichoice' if _is_multi(typ) else 'choice')
    for section in ('questions','location_questions'):
        vals=data.get(section) or []
        if isinstance(vals,dict): vals=vals.get('questions') or []
        if isinstance(vals,list):
            for q in vals: parse_question(q,section)
    comp=data.get('compliance') or []
    if isinstance(comp,dict): comp=comp.get('questions') or [comp]
    if isinstance(comp,list):
        for item in comp:
            # Compliance is commonly a wrapper object whose actual prompts live in .questions.
            if isinstance(item,dict) and isinstance(item.get('questions'),list):
                for q in item['questions']: parse_question(q,'compliance',item.get('label') or item.get('name') or '')
            else: parse_question(item,'compliance')
    demo=data.get('demographic_questions') or []
    if isinstance(demo,dict): demo=demo.get('questions') or []
    if isinstance(demo,list):
        for q in demo: parse_question(q,'demographic_questions')
    # Preserve source field/section while eliminating duplicate controls returned by wrapped feeds.
    unique=OrderedDict()
    for row in out: unique[(row[5],row[1])]=row
    return list(unique.values())

def greenhouse_api_url(slug,jid,portal='Greenhouse'):
    # US and EU Greenhouse boards use the same public API hostname.
    return f'https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{jid}?questions=true'

def collect_greenhouse(url,company):
    try: slug,jid=gh_parts(url)
    except Unavailable:
        _,page,_=get(url); slug,jid=gh_parts(url,page)
    api=greenhouse_api_url(slug,jid,portal_for(url))
    _,data,_=get_json(api)
    return gh_questions(data),'Greenhouse public question feed'

# ---------------- Static form parsing ----------------
class FormParser(HTMLParser):
    """Group selects, radio peers, and checkbox peers into one row per question."""
    def __init__(self):
        super().__init__(convert_charrefs=True); self.items=[]; self.cur=None; self.labels_by_for={}; self.fieldsets=[]; self.label_for=None; self.in_label=False; self.label_buf=[]; self.in_legend=False; self.legend_buf=[]; self.option_text=False; self.card=None; self.card_depth=0; self.in_app_label=False; self.in_question_text=False; self.question_buf=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs); tag=tag.lower(); classes=set((a.get('class') or '').split())
        if tag=='li':
            if 'application-question' in classes:
                self.card={'label':'','depth':1}; self.card_depth=1
            elif self.card is not None:
                self.card_depth+=1; self.card['depth']=self.card_depth
        if tag=='div' and self.card is not None and 'application-label' in classes: self.in_app_label=True
        if tag=='div' and self.card is not None and self.in_app_label and 'text' in classes:
            self.in_question_text=True; self.question_buf=[]
        if tag=='label': self.in_label=True; self.label_buf=[]; self.label_for=a.get('for')
        if tag=='legend': self.in_legend=True; self.legend_buf=[]
        if tag=='fieldset': self.fieldsets.append('')
        legend=self.fieldsets[-1] if self.fieldsets else ''
        if tag=='select':
            self.cur={'kind':'choice','field':a.get('name') or a.get('id') or f'field_{len(self.items)}','id':a.get('id'),'required':'required' in a or a.get('aria-required')=='true','options':[],'label':a.get('aria-label') or self.labels_by_for.get(a.get('id') or a.get('name','')) or (self.card or {}).get('label') or legend}
        elif tag=='option' and self.cur is not None:
            self.option_text=bool(a.get('value','')) or bool(a.get('label'))
            if self.option_text: self.cur['options'].append((a.get('label') or '').strip())
        elif tag=='input' and a.get('type','text').lower() in ('radio','checkbox'):
            typ=a.get('type').lower(); key=a.get('name') or a.get('id') or f'field_{len(self.items)}'
            found=next((x for x in reversed(self.items) if x['field']==key),None)
            if not found:
                found={'kind':'choice' if typ=='radio' else 'multichoice','field':key,'id':a.get('id'),'required':False,'options':[],'label':a.get('aria-label') or (self.card or {}).get('label') or legend}; self.items.append(found)
            found['required']=bool(found['required'] or 'required' in a or a.get('aria-required')=='true')
            if not found.get('label'): found['label']=(self.card or {}).get('label') or legend
            value=a.get('value') or a.get('aria-label')
            if value and value not in found['options']: found['options'].append(value)
        elif tag=='button' and (a.get('aria-haspopup')=='listbox' or a.get('role')=='combobox'):
            self.items.append({'kind':'choice','field':a.get('name') or a.get('id') or f'button_{len(self.items)}','id':a.get('id'),'required':a.get('aria-required')=='true','options':[],'label':a.get('aria-label') or legend})
    def handle_endtag(self,tag):
        tag=tag.lower()
        if tag=='option': self.option_text=False
        if tag=='select' and self.cur:
            if self.cur['options']: self.items.append(self.cur)
            self.cur=None
        if tag=='label':
            text=' '.join(''.join(self.label_buf).split())
            if self.label_for: self.labels_by_for[self.label_for]=text
            self.in_label=False; self.label_for=None
        if tag=='legend':
            if self.fieldsets: self.fieldsets[-1]=' '.join(''.join(self.legend_buf).split())
            self.in_legend=False
        if tag=='div' and self.in_question_text:
            if self.card is not None: self.card['label']=' '.join(''.join(self.question_buf).split()).strip()
            self.in_question_text=False
        elif tag=='div' and self.in_app_label: self.in_app_label=False
        if tag=='li' and self.card is not None:
            self.card_depth-=1
            if self.card_depth<=0: self.card=None; self.card_depth=0
        if tag=='fieldset' and self.fieldsets: self.fieldsets.pop()
    def handle_data(self,data):
        if self.in_label: self.label_buf.append(data)
        if self.in_legend: self.legend_buf.append(data)
        if self.in_question_text: self.question_buf.append(data)
        if self.option_text and self.cur is not None:
            s=' '.join(data.split())
            if s and self.cur['options'] and self.cur['options'][-1]=='': self.cur['options'][-1]=s
            elif s and (not self.cur['options'] or self.cur['options'][-1]!=s): self.cur['options'].append(s)
    def rows(self):
        out=[]
        for i,x in enumerate(self.items):
            label=x.get('label') or self.labels_by_for.get(x.get('id') or x['field'],'')
            if x['options']: out.append((x['kind'],x['field'],html.unescape(label).strip(),bool(x['required']),list(x['options']),'application'))
        return out

def parse_form_html(body):
    p=FormParser(); p.feed(body); return p.rows()

# ---------------- Lever hosted /apply forms ----------------
class LeverTemplateParser(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.templates={}
    def handle_starttag(self,tag,attrs):
        if tag.lower()!='input': return
        a=dict(attrs); name=a.get('name','')
        m=re.fullmatch(r'(cards|surveysResponses)\[([^]]+)\]\[baseTemplate\]',name)
        if not m or not a.get('value'): return
        try: self.templates[(m.group(1),m.group(2))]=json.loads(html.unescape(a['value']))
        except (ValueError,TypeError): pass

def _lever_control_label(body,name):
    """Associate a name with its nearest preceding application-label element."""
    escaped=re.escape(name)
    m=re.search(r'name=[\"\\\']'+escaped+r'[\"\\\']',body)
    if not m: return ''
    pos=m.start(); labels=[]
    if name.startswith('consent['):
        alt=re.search(r'<p\b[^>]*class=[\"\\\'][^\"\\\']*application-answer-alternative[^\"\\\']*[\"\\\'][^>]*>(.*?)</p>',body[pos:],re.I|re.S)
        if alt: return ' '.join(html.unescape(re.sub(r'<[^>]+>',' ',alt.group(1))).split())
    for lm in re.finditer(r'<div\b[^>]*class=[\"\\\'][^\"\\\']*application-label[^\"\\\']*[\"\\\'][^>]*>(.*?)</div>',body,re.I|re.S):
        txt=re.sub(r'<[^>]+>',' ',lm.group(1)); txt=' '.join(html.unescape(txt).replace('✱','').split())
        if lm.start()<pos and txt: labels.append((lm.start(),txt))
    return labels[-1][1] if labels else ''

def lever_apply_url(url):
    u=urlparse(url); path=u.path.rstrip('/')
    if not path.endswith('/apply'): path += '/apply'
    return urlunparse((u.scheme or 'https',u.netloc,path,u.params,u.query,''))

def lever_rows(body):
    tp=LeverTemplateParser(); tp.feed(body)
    controls=parse_form_html(body); by_name={r[1]:r for r in controls}; out=[]; used=set()
    for (prefix,card_id),template in tp.templates.items():
        card_name=template.get('text') or ('survey' if prefix=='surveysResponses' else 'custom questions')
        for i,f in enumerate(template.get('fields') or []):
            if not isinstance(f,dict): continue
            typ=str(f.get('type') or '').lower()
            if not any(t in typ for t in ('choice','select','checkbox','radio')): continue
            name=(f'cards[{card_id}][field{i}]' if prefix=='cards' else f'surveysResponses[{card_id}][responses][field{i}]')
            control=by_name.get(name)
            raw=f.get('options') or f.get('selectableValues') or f.get('values') or []
            opts=_options(raw)
            if control: opts=list(OrderedDict.fromkeys(opts+_options(control[4])))
            multi=any(x in typ for x in ('checkbox','multi'))
            section=('survey:' if prefix=='surveysResponses' else 'custom:')+card_name
            _append_choice(out,section,name,f.get('text') or f.get('label') or card_name,f.get('required'),opts,'multichoice' if multi else 'choice')
            used.add(name)
    # Lever renders its built-in pronouns list as a checkbox group plus a nameless Custom checkbox.
    pronouns=next((i for i,r in enumerate(controls) if r[1]=='pronouns'),None)
    custom=next((r for r in controls if r[1]=='customPronounsOption'),None)
    if pronouns is not None and custom:
        r=controls[pronouns]
        opts=list(OrderedDict.fromkeys(_options(r[4])+_options(custom[4])))
        controls[pronouns]=(r[0],r[1],_lever_control_label(body,r[1]) or r[2],r[3],opts,r[5])
        by_name[r[1]]=controls[pronouns]
    # Standard application questions and any controls not represented by a baseTemplate.
    for row in controls:
        if row[1] in used or row[1]=='customPronounsOption': continue
        label=row[2] or _lever_control_label(body,row[1])
        section=row[5]
        if row[1].startswith('surveysResponses['): section='survey:demographic survey'
        _append_choice(out,section,row[1],label,row[3],row[4],row[0])
    unique=OrderedDict()
    for r in out: unique[(r[5],r[1])]=r
    return list(unique.values())

def collect_lever(url):
    form_url=lever_apply_url(url)
    _,body,_=get(form_url)
    return lever_rows(body),'Lever public /apply form HTML and baseTemplate JSON'

# ---------------- Ashby public read-only GraphQL form ----------------
ASHBY_QUERY='query ApiJobPosting($o: String!, $j: String!) { jobPosting(organizationHostedJobsPageName: $o, jobPostingId: $j) { applicationForm { sections { fieldEntries { field } } } surveyForms { sections { fieldEntries { field } } } } }'
def _walk_option_values(value):
    if isinstance(value,list):
        return _options(value)
    if isinstance(value,dict):
        for k in ('selectableValues','options','values','answerOptions'):
            if isinstance(value.get(k),list): return _options(value[k])
        for v in value.values():
            got=_walk_option_values(v)
            if got: return got
    return []

def ashby_rows(data):
    result=data.get('data') or {}; job=result.get('jobPosting')
    if job is None:
        if result or not data.get('errors'): raise Gone('Ashby jobPosting was null (posting gone)')
        raise Unavailable('Ashby GraphQL returned errors')
    out=[]
    forms=[('applicationForm',job.get('applicationForm'))]
    for i,sf in enumerate(job.get('surveyForms') or []): forms.append((f'surveyForm_{i+1}',sf))
    for form_name,form in forms:
        if not isinstance(form,dict): continue
        for si,section in enumerate(form.get('sections') or []):
            sec_name=f'{form_name}:{section.get("title") or si+1}'
            for ei,entry in enumerate(section.get('fieldEntries') or []):
                f=entry.get('field') if isinstance(entry,dict) else None
                if not isinstance(f,dict): continue
                typ=str(f.get('type') or '').lower()
                opts=_walk_option_values(f)
                if typ=='boolean' and not opts: opts=['Yes','No']
                is_multi=typ in ('multivalueselect','multiselect') or bool(f.get('isMany'))
                if opts:
                    _append_choice(out,sec_name,f.get('path') or f.get('id') or f'field_{si}_{ei}',f.get('title') or f.get('humanReadablePath') or '',not bool(f.get('isNullable',True)),opts,'multichoice' if is_multi else 'choice')
    return out

def collect_ashby(url):
    parts=[x for x in urlparse(url).path.split('/') if x and x not in ('application','apply')]
    if len(parts)<2: raise Unavailable('Ashby org/posting id not found in URL')
    org,jid=parts[0],parts[1]
    endpoint='https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting'
    payload={'operationName':'ApiJobPosting','query':ASHBY_QUERY,'variables':{'o':org,'j':jid}}
    _,data,_=post_readonly_json(endpoint,payload)
    return ashby_rows(data),'Ashby read-only ApiJobPosting GraphQL query'

# ---------------- Workable public form JSON ----------------
def workable_shortcode(url):
    u=urlparse(url); seg=[x for x in u.path.split('/') if x]
    if 'view' in seg:
        i=seg.index('view'); return seg[i+1] if i+1<len(seg) else None
    if 'j' in seg:
        i=seg.index('j'); return seg[i+1] if i+1<len(seg) else None
    q=parse_qs(u.query)
    return (q.get('shortcode') or [None])[0]

def workable_rows(data):
    out=[]
    groups=data if isinstance(data,list) else data.get('sections') or data.get('form') or []
    if isinstance(groups,dict): groups=[groups]
    for gi,group in enumerate(groups):
        if not isinstance(group,dict): continue
        section=group.get('name') or group.get('title') or f'application_{gi+1}'
        for fi,f in enumerate(group.get('fields') or []):
            if not isinstance(f,dict): continue
            typ=str(f.get('type') or '').lower(); opts=f.get('options') or f.get('choices') or f.get('values') or []
            if typ in ('boolean','yes_no','yes-no') and not opts: opts=['Yes','No']
            if typ not in ('dropdown','select','multiple','multi_select','multiselect','radio','checkbox','boolean','yes_no','yes-no') and not opts: continue
            multi=(typ in ('multiple','multi_select','multiselect','checkbox') and not f.get('singleOption')) or bool(f.get('multiple'))
            _append_choice(out,section,f.get('id') or f.get('key') or f'field_{fi}',f.get('label') or f.get('name') or f.get('body') or '',f.get('required'),opts,'multichoice' if multi else 'choice')
    return out

def collect_workable(url):
    code=workable_shortcode(url)
    if not code: raise Unavailable('Workable shortcode not present in job URL')
    host='jobs.workable.com' if urlparse(url).netloc.lower()=='jobs.workable.com' else 'apply.workable.com'
    _,data,_=get_json(f'https://{host}/api/v1/jobs/{code}/form')
    return workable_rows(data),'Workable public apply form JSON endpoint'

# ---------------- SmartRecruiters / Workday public application pages ----------------
def application_url(url):
    u=urlparse(url); path=u.path.rstrip('/')
    if not path.endswith('/apply'): path += '/apply'
    return urlunparse((u.scheme or 'https',u.netloc,path,u.params,u.query,''))

def collect_html_portal(url):
    form_url=application_url(url)
    _,body,_=get(form_url)
    if re.search(r'job (?:has )?expired|position is no longer available|this job is no longer available',body,re.I):
        raise Gone('application route says the job has expired')
    rows=parse_form_html(body)
    # HTML may carry JSON hydration data for static widgets; generic select/radio/checkbox parser is safe.
    return rows,('server-rendered application page' if rows or re.search(r'<form\b',body,re.I) else 'application route HTML; no extractable form controls')

def collect_one(url,company):
    portal=portal_for(url)
    if portal.startswith('Greenhouse'):
        rows,method=collect_greenhouse(url,company); return portal,rows,method,True
    if portal=='Ashby':
        rows,method=collect_ashby(url); return portal,rows,method,True
    if portal=='Lever':
        rows,method=collect_lever(url); return portal,rows,method,True
    if portal=='Workable':
        rows,method=collect_workable(url); return portal,rows,method,True
    if portal in ('SmartRecruiters','Workday'):
        rows,method=collect_html_portal(url)
        is_form=bool(rows) or method.startswith('server-rendered application')
        return portal,rows,method,is_form
    raise Unavailable(f'unsupported portal: {portal}')

SCHEMA='''CREATE TABLE IF NOT EXISTS questions(portal TEXT NOT NULL, company TEXT NOT NULL, advert_url TEXT NOT NULL, section TEXT NOT NULL, field TEXT NOT NULL, label TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('choice','multichoice')), required INTEGER NOT NULL, options_json TEXT NOT NULL, fetched_at TEXT NOT NULL, PRIMARY KEY(advert_url,section,field));
CREATE TABLE IF NOT EXISTS collection_runs(advert_url TEXT PRIMARY KEY, portal TEXT NOT NULL, company TEXT NOT NULL, fetched_at TEXT NOT NULL, status TEXT NOT NULL, question_count INTEGER NOT NULL DEFAULT 0, note TEXT);
CREATE INDEX IF NOT EXISTS questions_wordings_idx ON questions(portal,label,kind);'''
def init_db(db): db.executescript(SCHEMA); db.commit()
def stored(db,url): return db.execute('SELECT 1 FROM collection_runs WHERE advert_url=? AND status!=\'blocked\'',(url,)).fetchone() is not None

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--csv',default='adverts.csv'); ap.add_argument('--db',default='wordings.sqlite')
    ap.add_argument('--limit',type=int,default=0,help='number of successful application forms to read (0 = no cap)')
    ap.add_argument('--max-companies',type=int,default=0,help='optional safety cap on distinct company groups')
    ap.add_argument('--portal',help='filter by portal name, e.g. Greenhouse EU or Workday')
    ap.add_argument('--delay',type=float,default=1.0,help='seconds between public requests; values below 1 are raised to 1')
    args=ap.parse_args(argv); delay=max(1.0,args.delay)
    con=sqlite3.connect(args.db); init_db(con)
    with open(args.csv,encoding='utf-8-sig',newline='') as f: data=list(csv.DictReader(f))
    groups=OrderedDict()
    for row in data:
        url=(row.get('job_url') or row.get('advert_url') or '').strip(); company=(row.get('company') or '').strip()
        if not url: continue
        portal=portal_for(url)
        if args.portal and portal.lower()!=args.portal.lower(): continue
        groups.setdefault((portal,company),[]).append(url)
    ordered=list(groups.items())
    if args.max_companies: ordered=ordered[:args.max_companies]
    total=len(ordered); attempted=forms=questions=blocked=errors=gone=skipped=0
    blocked_hosts=set()
    for company_num,((portal,company),urls) in enumerate(ordered,1):
        if args.limit and forms>=args.limit: break
        # Stop at the same host after it denied a request; the block is persisted across runs.
        urls=[u for u in urls if not (request_hosts(u) & blocked_hosts)]
        if any(con.execute("SELECT 1 FROM collection_runs WHERE advert_url=? AND status='read'",(u,)).fetchone() for u in urls):
            skipped+=1; continue
        pending=[u for u in urls if not stored(con,u)]
        if not pending: skipped+=1; continue
        for url in pending:
            if args.limit and forms>=args.limit: break
            attempted+=1; print(f'[{company_num}/{total}] {portal} | {company} | {url}',flush=True)
            stamp=datetime.now(timezone.utc).isoformat()
            try:
                p,rows,method,form_read=collect_one(url,company)
                for r in rows:
                    kind,field,label,required,opts,section=r
                    con.execute('INSERT OR REPLACE INTO questions VALUES(?,?,?,?,?,?,?,?,?,?)',(p,company,url,section,str(field),label,kind,int(bool(required)),json.dumps(opts,ensure_ascii=False),stamp))
                status='read' if form_read else 'inspected'
                con.execute('INSERT OR REPLACE INTO collection_runs VALUES(?,?,?,?,?,?,?)',(url,p,company,stamp,status,len(rows),method)); con.commit()
                questions+=len(rows)
                if form_read: forms+=1
                print(f'  form_read={int(form_read)} dropdowns={len(rows)} ({method})',flush=True)
                break
            except Blocked as e:
                blocked+=1; blocked_host=e.host or urlparse(url).netloc.lower(); blocked_hosts.add(blocked_host)
                note=json.dumps({'error':str(e),'blocked_host':blocked_host})
                con.execute('INSERT OR REPLACE INTO collection_runs VALUES(?,?,?,?,?,?,?)',(url,portal,company,stamp,'blocked',0,note)); con.commit()
                print(f'  BLOCKED: {e}; host {blocked_host} is skipped for the rest of this run.',flush=True)
                break
            except Gone as e:
                gone+=1; print(f'  gone: {e}; trying this company\'s next advert if available.',flush=True)
            except Exception as e:
                errors+=1; print(f'  error: {type(e).__name__}: {e}',flush=True)
                break
            finally:
                time.sleep(max(delay,5.0) if portal=='Workable' else delay)
    print(f'Summary: attempted={attempted}, forms_read={forms}, dropdowns_found={questions}, gone={gone}, skipped_stored={skipped}, errors={errors}, blocked={blocked}')
    con.close()
    export(args.db)
    return 2 if blocked else (1 if errors else 0)
if __name__=='__main__': sys.exit(main())
