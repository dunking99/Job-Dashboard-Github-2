"""Write dropdowns.csv and dropdowns.xlsx from wordings.sqlite. collect.py runs this after each collection."""
import csv, json, os, re, sqlite3, sys, zipfile
from pathlib import Path
from xml.sax.saxutils import escape

CSV_HEADER = ['Field', 'Label', 'Kind', 'Options']
# Workbook columns. The CSV's four come last, so rules below count them from the end.
HEADER = ['Portal', 'Company', 'Advert URL', 'Section'] + CSV_HEADER
WIDTHS = {'Portal': 14, 'Company': 28, 'Advert URL': 60, 'Section': 14, 'Field': 30, 'Kind': 14}  # others 80
CELL_LIMIT = 32767  # Excel's maximum; longer Options run on into extra columns
GAP = 7  # empty rows between batches on a topic page
ORIENTATION = re.compile(r'sexual\s*(orientation|identi)|sexuality|lgbt', re.I)
ORIENTATION_ANSWER = re.compile(r'(heterosexual|straight|gay|lesbian|bi|bisexual|homosexual)\b', re.I)
ASKS_ORIENTATION = re.compile(r'how would you describe your sexual|'
                              r'do you (identify|consider yourself)( as)?( a member of the)? (lgbt|lesbian)', re.I)
ETHNIC_OPTION = re.compile(r'\bwhite\b|\bblack\b|\basian\b|mixed race|middle.eastern', re.I)

# Topic of a question, from its label. First rule that matches wins; no match means Other.
# Recording questions come before the consent rule so "interview recording consent" is AI.
TOPIC_LABEL_RULES = [
    ('Pronouns and sex', r'pronoun|\bsex\b|assigned at birth|transgender|\btrans\b|intersex|^title$'),
    ('Ethnicity', r'ethnic|\brace\b|racial|hispanic|latin[oax]\b|skin colou?r|^white\b|\bblack\b|\basian\b|african|caribbean|mixed (ethnic|race)'),
    ('Disability and adjustments', r'disab|neurodiver|neurotyp|health condition|medical condition|long.term (health|condition)|illness|chronic|impairment|mental health|reasonable (adjustment|accommodation)|accommodation|accessib|essential (job )?functions'),
    ('Veteran and military', r'veteran|military|armed (forces|services)|national guard|uniformed service|reserve forces'),
    ('Age, religion and marital', r'how old|\bage\b|at least 18|over (the age of )?18|\b18\b|religio|\bfaith\b|marital|married|church|attend (church|mosque|temple|synagogue)|civil partner|date of birth|\bdob\b|community background'),
    ('Visa sponsorship', r'sponsor|\bvisa\b'),  # answers are inverted (Yes = needs sponsorship), so kept apart
    ('Right to work and citizenship', r'right to work|rights? to (live and )?work|work (authori[sz]ation|permit|eligib|rights?|visa)|authori[sz]ed to work|eligib\w* to work|eligible to be employed|legally (entitled|allowed|permitted|able|authori)|entitled to work|\bvisa\b|sponsor|\brtw\b|citizen|nationalit|immigration|settled status|u\.s\. person|us person|export control|working rights|full working|passport|employment eligibility|work pass|residen(t|cy) status|permission to work'),
    ('Social background and caring', r'type of school|school (did|were) you|secondary school|state school|independent school|free school meals|parent.{0,40}(degree|university|occupation|educat|job|work)|occupation of your|socio.?economic|first.generation|first in (your )?family|caring|carer|caregiv|care leaver|in care\b|refugee|asylum|household|dependants?\b|dependents?\b|parental status|children|child ?care'),
    ('Diversity (general)', r'divers|demographic|under.?represented|equal opportunit|self.identif|minority|national identity|belong to'),
    ('Security, criminal and checks', r'clearance|criminal|convict|offen[cs]e|background (check|screen)|drug (test|screen)|\bdbs\b|credit check|sanction|driv(ing|er)s?.{0,15}licen|licen[cs]e.{0,15}driv|felony|legal name|politically exposed'),
    ('How you heard', r'hear (about|of)|heard (about|of)|find out about|how did you (first )?(find|come|learn|discover|get|hear)|get to know|where did you (find|see|learn)|\breferr|refer you|source of|channel|job board|found (us|this|the)|learn about (us|this)|influenc|prompted'),
    ('Contact preferences', r'\bsms\b|text messag|\btexts?\b|whatsapp|phone|email (me|us|you)|contact (me|us|you) (by|via|through)|contact preference|communication (method|preference)|how would you like|receive (updates|communication|marketing|news|texts|emails|information)|newsletter|opt.?in|marketing (emails?|communications?|messages?|updates?)|mailing|how should we communicate|communicate with you'),
    ('Future jobs and talent pool', r'future|other roles|considered for|talent (pool|community|network|bank)|on file|keep (your|my|me)? ?(details|information|application)|can contact me'),
    ('Salary and pay', r'salary|compensation|remuneration|\bpay\b|expected (rate|package)|day rate|\bote\b|per hour|\bband\b|cost to company|\bbonus\b|£|base \+'),
    ('Start date, notice and hours', r'notice period|start date|when (can|could|are|would).{0,30}(start|available|join)|availab|earliest|full.?time|part.?time|shift|weekend|overtime|on.?call|hours|fixed.term|time.?zone|travel|transport|working pattern|desired employment|contract type|timeline|start(ing)? (work|date)'),
    ('Location and office', r'locat|relocat|office|hybrid|remote|commut|on.?site|onsite|based in|\bbased\b|do you (currently )?(live|reside)|currently (in|living|based|reside)|residence|\bresid|country|\bcity\b|region|in.person|days (a|per) week|\bstate\b|province|address|postcode|\bzip\b|\bwhere\b'),
    ('Education and qualifications', r'degree|universit|graduat|education|qualif|\bgpa\b|grades?\b|a.level|gcse|\bstud(y|ies|ent|ying)\b|college|school|major\b|accounta|certif|\bacca\b|\baca\b|\bcfa\b|bar admi|admitted|\bphd\b|master|licen[cs]e to|\brbt\b|bcba|board.certified|personal training'),
    ('Employer history and conflicts', r'(previously|formerly|ever|currently|in the past|before).{0,60}(work|employ|appli|interview|intern|contract)|former (employee|colleague)|previous(ly)? (employ|work|appli|interview)|past employ|employment (gap|status|history)|\bgap\b|relative|family member|related to|know (anyone|someone)|personal relationship|conflict of interest|non.?compete|non.?solicit|restrictive|post.employment|government|public official|current .{0,40}employee|history with|non.?compet\w*|interviewed (with|at)|applied (to|for|with|before)|current employer|employed by|have you (ever )?worked (at|for) '),
    ('AI and recording', r'record(ing|ed)?|transcri|note.?tak|brighthire|metaview'),
    ('Consent and declarations', r'consent|privacy|gdpr|personal (data|information)|data (protection|processing|retention|sharing|transfer|policy|notice)|acknowledg|i agree|agree to|do you agree|i certify|certif(y|ies) (that|the)|i confirm|confirm (that|you|your|the)|declar|i understand|please read|have you read|i have read|attest|affirm|accurate|truthful|\bterms\b|i hereby|hereby|by (clicking|submitting|checking|ticking|signing|continuing|applying)|authori[sz]e (mthree|us|the|company)|i authori[sz]e|notice|statement|background'),
    ('AI and recording', r'\bai\b|artificial intelligence|chatgpt|\bllms?\b|generative|claude|machine learning|\bbots?\b|captcha|are you human|record(ing|ed)?|transcri|note.?tak|brighthire|metaview'),
    ('Languages', r'(?<!programming )(?<!coding )language|fluen|speak|english|german|french|spanish|mandarin|dutch|portuguese|italian|japanese|welsh|gaelic'),
    ('Role and team preference', r'which (role|team|position|department|office|area|discipline|opportunit|track|programme|program|of the following)|interested in|preference|prefer to (work|join)|looking for|why (do|are) you|primary area|speciali[sz]ation|discipline|department|best describes|team matching|career path|seniority'),
    ('Experience and skills', r'experience|budget|years|proficien|familiar|skill|have you|are you comfortable|comfortable|knowledge|expertise|rate your|are you able|able to|do you have|how (many|much|often)|what (tools|technolog|type|kind|level)|select all|managed|built|sold|quota|portfolio|programming|coding|software|tools?\b|claude|microsoft|excel|sql|python|java'),
]

# Checked only after TOPIC_LABEL_RULES, so a label that already has a topic never changes topic.
TOPIC_FALLBACK_RULES = [
    ('Right to work and citizenship', r'right.to.work|authori[sz]ation to work|working authori[sz]ation|employment eligibility'),
    ('Disability and adjustments', r'accommodate'),
    ('Age, religion and marital', r'community (to which|you belong)'),
    ('Pronouns and sex', r'male or female|what do you identify as'),
    ('Veteran and military', r'identify with any of the following'),
    ('Start date, notice and hours', r'how soon|employment type|type of employment|annual leave|time off|working from \d|9:00 am|commit to working|\bftc\b|staying with us|status of your job search'),
    ('Location and office', r'moving to|move there|work format|working model|onboarded in'),
    ('Employer history and conflicts', r'\b(current|former|previous|past)\b.{0,25}\b(employee|staff|contractor|associate)|employee of|affiliate|subsidiary|staff members|work at |directorship|outside work|restrict your ability|outstanding offers|same position|layoff|own, operate|network partner|current wpp|recent/current employment|previous eqt|affiliat|associated with|relationship to|former or current|team member|active patient'),
    ('Education and qualifications', r'academ|class level|board eligible|registered with|extracurricular|univeristy|registration'),
    ('Security, criminal and checks', r'security licen'),
    ('Contact preferences', r'contacted|contact method|connecting with'),
    ('Consent and declarations', r'non.disclosure|confidential information|double.check|reference check|data is safe|your data|keeping your data|^authori[sz]ation$'),
    ('AI and recording', r'automated script|spoofing|verify you are a human|include the word|recogni[sz]e the dropdown'),
    ('Salary and pay', r'paid in|part payment|^currency$'),
    ('How you heard', r'brought you|found out about|applied through|organisation source|^source$'),
    ('Role and team preference', r'area of interest|agency of interest|area of the agency|business area|speciali|specialty|area of focus|domain|value proposition|sector|motivat|encourag|tangible factors|ideal work|culture|team wins|account executive|account type|team within'),
    ('Experience and skills', r'confident in|competent in|understanding of|contract value|scale of|facing|enabled a|suite of|type\(s\) of service|direct reports|job level|core strengths|attended|asset class|current user of|traded'),
]

# Topic pages, in sheet order: (sheet name, field column pattern, options test for Other-labelled rows).
TOPIC_PAGES = [
    ('Ethnicity', r'race|eeo\[race\]|_systemfield_eeoc_race', lambda r: sum(bool(ETHNIC_OPTION.search(str(o))) for o in json.loads(r[-1])) >= 2),
    ('Disability and adjustments', r'eeo\[disability\]|disability_status', None),
    ('Pronouns and sex', r'pronouns', None),
    ('Languages', None, None),
    ('Veteran and military', r'veteran_status|eeo\[veteran\]|_systemfield_eeoc_veteran_status', None),
    ('Salary and pay', None, None),
    ('Social background and caring', None, None),
    ('Diversity (general)', None, None),
    ('Security, criminal and checks', None, None),
    ('Role and team preference', None, None),
    ('Age, religion and marital', None, None),
    ('Education and qualifications', None, None),
    ('Start date, notice and hours', None, None),
    ('Future jobs and talent pool', None, None),  # no field batch: its consent fields hold 14 rows of other topics
    ('AI and recording', r'_systemfield_recording_consent', None),
    ('Contact preferences', None, None),
    ('Consent and declarations', None, None),
    ('How you heard', None, None),
    ('Experience and skills', None, None),
    ('Employer history and conflicts', None, None),
    ('Visa sponsorship', None, None),
    ('Right to work and citizenship', None, None),
    ('Location and office', r'_systemfield_location|opportunitylocationid', None),
]


def cell(value):
    # Text comes from job sites: stop a spreadsheet running it as a formula.
    return "'" + value if value.startswith(('=', '+', '-', '@')) else value


def take(rows, *matches):
    """Pull one batch per match off rows, in order. Returns (batches, what is left)."""
    batches = []
    for match in matches:
        batches.append([r for r in rows if match(r)])
        rows = [r for r in rows if not match(r)]
    return batches, rows


def spaced(batches):
    """Join the non-empty batches with GAP empty rows between them."""
    out = []
    for batch in filter(None, batches):
        out += ([('',) * len(HEADER)] * GAP if out else []) + batch
    return out


def orientation_options(row):
    # Needs real answers: "Lesbians Who Tech" in a how-did-you-hear list must not count.
    options = [str(o).strip() for o in json.loads(row[-1])]
    return (sum(bool(ORIENTATION_ANSWER.match(o)) for o in options) >= 2
            or any(re.search(r'lgbt|sexual orientation', o, re.I) for o in options))


def topic_of(label):
    label = re.sub(r'\s+', ' ', label.replace('*', '')).strip().lower()
    return next((name for name, pattern in TOPIC_LABEL_RULES + TOPIC_FALLBACK_RULES if re.search(pattern, label)), 'Other')


def topic_page(rows, name, field, options):
    """One topic's batches, in the same order as Gender: field, then label, then options."""
    matches = [lambda r: field and re.fullmatch(field, r[-4].lower()),
               lambda r: topic_of(r[-3]) == name]
    if options:
        matches.append(lambda r: topic_of(r[-3]) == 'Other' and options(r))
    return take(rows, *matches)


def write_xlsx(path, sheets):
    """Plain-text workbook using only the standard library.
    sheets: [(name, header, rows)]; the last column of each is Options."""
    main = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    kind = 'application/vnd.openxmlformats-officedocument.spreadsheetml.'

    def text(value):
        value = escape(re.sub(r'[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]', '', value))
        return f'<c t="inlineStr"><is><t xml:space="preserve">{value}</t></is></c>'

    def sheet(header, rows):
        parts = max(1, *(-(-len(r[-1]) // CELL_LIMIT) for r in rows)) if rows else 1
        widths = ''.join(f'<col min="{i}" max="{i}" width="{WIDTHS.get(name, 80)}" customWidth="1"/>'
                         for i, name in enumerate(header, 1))
        rows = [header + [f'Options {n}' for n in range(2, parts + 1)]] + [
            list(r[:-1]) + [r[-1][i:i + CELL_LIMIT] for i in range(0, len(r[-1]), CELL_LIMIT)] for r in rows]
        body = ''.join('<row>' + ''.join(map(text, r)) + '</row>' for r in rows)
        return (f'<worksheet xmlns="{main}"><sheetViews><sheetView workbookViewId="0">'
                '<pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews>'
                f'<cols>{widths}</cols><sheetData>{body}</sheetData></worksheet>')

    numbers = range(1, len(sheets) + 1)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   f'<Override PartName="/xl/workbook.xml" ContentType="{kind}sheet.main+xml"/>'
                   + ''.join(f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType="{kind}worksheet+xml"/>'
                             for n in numbers) + '</Types>')
        z.writestr('_rels/.rels',
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml',
                   f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
                   + ''.join(f'<sheet name="{escape(name)}" sheetId="{n}" r:id="rId{n}"/>'
                             for n, (name, *_) in zip(numbers, sheets)) + '</sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels',
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + ''.join(f'<Relationship Id="rId{n}" Type="{rel}/worksheet" Target="worksheets/sheet{n}.xml"/>'
                             for n in numbers) + '</Relationships>')
        for n, (_, header, rows) in zip(numbers, sheets):
            z.writestr(f'xl/worksheets/sheet{n}.xml', sheet(header, rows))


def export(db='wordings.sqlite', out=None):
    out = Path(out or Path(db).with_name('dropdowns.csv'))
    con = sqlite3.connect(db)
    rows = con.execute('SELECT portal,company,advert_url,section,field,label,kind,options_json '
                       'FROM questions ORDER BY rowid').fetchall()
    con.close()
    tmp = out.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        w.writerows([cell(v) for v in r[-4:]] for r in rows)
    os.replace(tmp, out)
    # Each topic page takes its rows off page 1's copy, in turn. Page 2 is what is left.
    gender, rest = take(rows, lambda r: r[-4].lower() == 'gender',
                        lambda r: 'gender' in r[-3].lower(),
                        lambda r: 'gender' in r[-1].lower())
    orientation, rest = take(rest, lambda r: ORIENTATION.search(r[-4]),
                             lambda r: ORIENTATION.search(r[-3]),
                             orientation_options)
    # Sexuality questions that landed on Gender (their answers say "Transgender") are copied, not moved.
    orientation.append([r for batch in gender for r in batch if ASKS_ORIENTATION.match(r[-3])])
    topics = []
    for name, field, options in TOPIC_PAGES:
        batches, rest = topic_page(rest, name, field, options)
        topics.append((name, batches))
    write_xlsx(tmp, [('Page 1', HEADER, rows), ('Page 2', HEADER, []),
                     ('Gender', HEADER, spaced(gender)), ('Sexual orientation', HEADER, spaced(orientation))]
               + [(name, HEADER, spaced(batches)) for name, batches in topics]
               + [('Other', HEADER, spaced([rest]))])
    os.replace(tmp, out.with_suffix('.xlsx'))
    print(f'Exported {len(rows)} rows to {out} and {out.with_suffix(".xlsx")} (Other: {len(rest)}, '
          f'Gender by field/label/options: {"/".join(str(len(x)) for x in gender)}, '
          f'Sexual orientation by field/label/options/copied: {"/".join(str(len(x)) for x in orientation)})')
    for name, batches in topics:
        print(f'{name} by field/label/options: {"/".join(str(len(x)) for x in batches)}')


if __name__ == '__main__':
    export(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('wordings.sqlite'))
