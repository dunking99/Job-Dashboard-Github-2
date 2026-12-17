"""The types of answer the filler knows. To add or change a type, edit this file only.

TYPES: (key in applicant.json, name, label on the About me page or None if not shown there, example wordings).
RULES: (pattern found in a question, type key). The first match wins, so their order matters.
TOPICS: the same, for questions checked before the right-to-work and RULES lookups.
CHOICES: for each type and answer, the ways forms word that answer, best first.
"""
import datetime
import json
import re
from pathlib import Path

TYPES = [
    ("first_name", "First / Given Name", "First name",
     ["first name", "given name", "forename"]),
    ("last_name", "Last / Family Name / Surname", "Last name",
     ["last name", "surname", "family name"]),
    ("_full_name", "Full Legal Name", None,
     ["full name", "legal name", "your name"]),
    ("preferred_name", "Preferred Name", "Preferred name",
     ["preferred name", "nickname"]),
    ("email", "Email Address", "Email address",
     ["email", "email address", "e-mail"]),
    ("phone", "Phone / Mobile Number", "Phone / Mobile number",
     ["phone", "mobile", "telephone", "contact number", "phone number", "cell phone"]),
    ("linkedin", "LinkedIn Profile URL", "LinkedIn profile URL",
     ["linkedin", "linkedin profile", "linkedin url"]),
    ("website", "Personal Website / Portfolio / GitHub", "Personal website / GitHub",
     ["website", "portfolio", "github"]),
    ("pronouns", "Pronouns", "Pronouns",
     ["pronouns", "preferred pronouns"]),
    ("address_line1", "Address Line 1 / Street", "Address line 1",
     ["address line 1", "street address", "home address"]),
    ("address_line2", "Address Line 2", "Address line 2",
     ["address line 2", "apartment"]),
    ("city", "Current City / Town", "Current city / location",
     ["city", "town", "current location", "where are you based"]),
    ("postcode", "Postal Code / Zip Code", "Postcode / Zip",
     ["postcode", "postal code", "zip code"]),
    ("county", "County / State / Region", "County / Region",
     ["county", "state", "region", "province"]),
    ("country", "Country of Residence", "Country of residence",
     ["country", "country of residence", "which country are you based"]),
    ("nationality", "Nationality / Citizenship", "Nationality / Citizenship",
     ["nationality", "citizenship"]),
    ("date_of_birth", "Date of Birth", "Date of birth (DD/MM/YYYY)",
     ["date of birth", "dob", "birth date"]),
    ("gender", "Gender Identity", "Gender identity",
     ["gender", "gender identity"]),
    ("ethnicity", "Ethnicity / Race", "Ethnicity / Race",
     ["ethnicity", "ethnic group", "ethnic origin", "race"]),
    ("disability", "Disability Status", "Disability status",
     ["disability", "disability status", "long term condition"]),
    ("sexual_orientation", "Sexual Orientation", "Sexual orientation",
     ["sexual orientation"]),
    ("current_employer", "Current Employer / Company", "Current employer / company",
     ["current employer", "current company", "employer name", "company name"]),
    ("current_title", "Current Job Title", "Current job title",
     ["current job title", "current title", "job title"]),
    ("school", "University / College", "University / Institution",
     ["university", "college", "institution attended", "school"]),
    ("secondary_school", "High School / Secondary School", "Secondary / High school",
     ["secondary school", "high school", "sixth form"]),
    ("degree", "Degree / Education Level", "Degree / Level of education",
     ["highest level of education", "qualification level", "degree level", "degree type"]),
    ("field_of_study", "Field of Study / Major / Subject", "Field of study / Major / Subject",
     ["major", "field of study", "degree subject", "undergraduate discipline", "subject studied"]),
    ("grade", "Grade / GPA / Classification", "Grade / GPA / Classification",
     ["grade", "gpa", "degree classification", "result achieved", "predicted grade"]),
    ("graduation_month_year", "Graduation Date (Month / Year)", "Graduation date (MM/YYYY)",
     ["graduation date", "graduation year", "when do you graduate"]),
    ("available_from", "Earliest Start Date / Available From", "Earliest start date / Available from",
     ["start date", "available to start", "available from", "earliest start date", "when can you start"]),
    ("right_to_work_uk", "Right to Work in UK", "Right to work in UK (Yes/No)",
     ["right to work in uk", "authorized to work in uk", "legal right to work uk"]),
    ("needs_sponsorship_uk", "Needs Visa Sponsorship in UK", "Needs visa sponsorship in UK (No/Yes)",
     ["visa sponsorship uk", "require sponsorship in the uk", "need visa sponsorship"]),
    ("right_to_work_us", "Right to Work in US", "Right to work in US (No/Yes)",
     ["authorized to work in the united states", "right to work in us"]),
    ("needs_sponsorship_us", "Needs Visa Sponsorship in US", "Needs visa sponsorship in US (Yes/No)",
     ["us visa sponsorship", "require sponsorship in the us"]),
    ("right_to_work_eu", "Right to Work in EU", "Right to work in EU (No/Yes)",
     ["right to work in eu", "authorized to work in the netherlands"]),
    ("needs_sponsorship_eu", "Needs Visa Sponsorship in EU", "Needs visa sponsorship in EU (Yes/No)",
     ["require a visa to work for the eu", "visa sponsorship eu"]),
    ("work_authorized_countries", "Countries with Right to Work", "Countries with right to work without sponsorship",
     ["for which countries do you have right to work", "which country do you possess right to work"]),
    ("heard_about", "How Did You Hear About Us / Source", "How did you hear about us / Source",
     ["how did you hear", "where did you hear", "source of application"]),
    ("religion", "Religion or Belief", "Religion or belief", ["religion", "religion or belief"]),
    ("marital_status", "Marital Status", "Marital status", ["marital status", "married or civil partnership"]),
    ("veteran", "Veteran / Armed Forces", "Armed forces veteran (No/Yes)", ["veteran status"]),
    ("hispanic", "Hispanic or Latino", "Hispanic or Latino (No/Yes)", ["are you hispanic or latino"]),
    ("lgbt", "LGBT+ Community", "Member of the LGBT+ community (No/Yes)", ["lgbt community"]),
    ("transgender", "Transgender", "Transgender (No/Yes)", ["do you identify as transgender"]),
    ("cisgender", "Gender Same as at Birth", "Gender same as at birth (Yes/No)", ["gender same as sex at birth"]),
    ("neurodivergent", "Neurodivergent", "Neurodivergent (No/Yes)", ["neurodiverse"]),
    ("reasonable_adjustments", "Adjustments Needed", "Need adjustments (No/Yes)", ["reasonable adjustments"]),
    ("diversity_groups", "Under-represented Group", "Under-represented group", ["under-represented group"]),
    ("school_type", "Type of School Attended", "Type of school at 11 to 16", ["type of school attended"]),
    ("free_school_meals", "Free School Meals", "Free school meals (No/Yes)", ["free school meals"]),
    ("main_household_earner_occupation", "Household Earner's Occupation", "Main earner's job when you were 14",
     ["main household earner occupation"]),
    ("first_in_family_at_university", "First in Family at University", "First in family at university (No/Yes)",
     ["first generation university"]),
    ("caring_responsibilities", "Caring Responsibilities", "Caring responsibilities (No/Yes)", ["carer"]),
    ("parental_status", "Parental Status", "Parental status", ["parental status"]),
    ("criminal_record", "Criminal Record", "Criminal record (No/Yes)", ["criminal convictions"]),
    ("conflicts_of_interest", "Conflicts of Interest / Related to Staff", "Conflicts of interest (No/Yes)",
     ["related to an employee", "conflict of interest"]),
    ("worked_here", "Worked for This Employer Before", None, ["have you worked here before"]),
    ("non_compete", "Non-compete / Restrictive Covenant", "Non-compete (No/Yes)", ["non-compete"]),
    ("notice_period", "Notice Period", "Notice period", ["notice period"]),
    ("hours", "Full or Part Time", "Full-time or part-time", ["full time or part time"]),
    ("english_level", "English Level", "English level", ["level of english"]),
    ("languages", "Languages", "Languages (separate with ;)", ["which languages do you speak"]),
    ("recording_and_ai_consent", "Recording / AI Note Consent", "Consent to recording and AI notes (Yes/No)",
     ["interview recording consent"]),
    ("talent_pool", "Talent Pool", "Keep me for future roles (Yes/No)", ["join our talent pool"]),
    ("preferred_contact", "Preferred Contact Method", "Preferred contact method", ["preferred method of contact"]),
    ("office_days", "Office Attendance", "Happy to work in the office (Yes/No)", ["happy to work from the office"]),
    ("lives_here", "Lives in London / UK", None, ["do you live in london"]),
    ("relocation", "Willing to Relocate", "Willing to relocate (No/Yes)", ["willing to relocate"]),
    ("travel_for_work", "Willing to Travel", "Willing to travel for work (Yes/No)", ["willing to travel"]),
    ("student", "Currently a Student", None, ["are you currently a student"]),
    ("over_18", "Aged 18 or Over", None, ["are you 18 or over"]),
    ("has_diploma", "High School Diploma", None, ["do you have a high school diploma"]),
    ("age", "Age", None, ["age range", "how old are you"]),
    ("sms_updates", "SMS / Text Message Updates", "SMS updates from recruiters (No/Yes)", ["sms consent"]),
    ("salary_expectation", "Salary Expectations", "Salary expectations", ["salary expectations", "expected salary"]),
    ("driving_licence", "Driving Licence", "Driving licence (Yes/No)", ["do you have a driving licence"]),
    ("ni_community", "Community Background (Northern Ireland)", "Northern Ireland community background",
     ["community background"]),
]

# The About me page shows the types in this order.
FORM_ORDER = """first_name last_name preferred_name email phone linkedin
website pronouns address_line1 address_line2 city postcode
county country nationality date_of_birth school secondary_school
degree field_of_study grade graduation_month_year current_employer current_title
available_from heard_about right_to_work_uk needs_sponsorship_uk right_to_work_eu needs_sponsorship_eu
right_to_work_us needs_sponsorship_us work_authorized_countries gender ethnicity disability
sexual_orientation religion marital_status veteran hispanic lgbt
transgender cisgender neurodivergent reasonable_adjustments diversity_groups school_type free_school_meals
main_household_earner_occupation first_in_family_at_university caring_responsibilities parental_status criminal_record
conflicts_of_interest non_compete notice_period hours english_level languages recording_and_ai_consent talent_pool
preferred_contact office_days relocation travel_for_work sms_updates salary_expectation driving_licence ni_community""".split()

RULES = [
    (r"^(full |legal |your )?name$|^first (and|&) last name|^full legal name|^name \(first and last\)", "_full_name"),
    (r"^preferred (first )?name", "preferred_name"),
    (r"^(legal )?(given|first) name|^forename", "first_name"),
    (r"^(legal )?(family|last) name|^surname", "last_name"),
    (r"address line ?1|^street|^address$|^address 1|home address", "address_line1"),
    (r"address line ?2|^address 2", "address_line2"),
    (r"post ?code|postal code|\bzip\b", "postcode"),
    (r"^(town|city)\b|town ?/ ?city|city ?/ ?town|^(current )?(city|location)$|where are you (currently )?based", "city"),
    (r"^county|^state|^region|province", "county"),
    (r"^(?:current\s+)?country(?:\s+of\s+(?:residence|origin))?$|^(?:in\s+)?which\s+country\s+are\s+you\s+(?:currently\s+)?(?:based|living|located)|country of employment|country are you applying from", "country"),
    (r"nationality|citizenship", "nationality"),
    (r"date of birth|\bdob\b|birth ?date", "date_of_birth"),
    (r"^(?:(?:what is|how would you describe|what best describes) your )?gender\b|^what gender do you identify as", "gender"),
    (r"ethnic|^race\b", "ethnicity"),
    (r"disab", "disability"),
    (r"sexual orientation", "sexual_orientation"),
    (r"phone device type|phone type", "phone_type"),
    (r"country phone code|phone country|country code", "phone_country_code"),
    (r"^(?:who\s+is\s+your\s+)?current\s+(?:employer|company|organi[sz]ation)|^company$|^organi[sz]ation$", "current_employer"),
    (r"current (job )?title|^title$", "current_title"),
    (r"(?:degree|academic|major|study|undergraduate|postgraduate|university|college)\s*(?:/\s*(?:college|university))?\s+subject|subject\s+(?:of\s+study|studied|area)|field of study|\bmajor\b|\b(?:undergrad(?:uate)?|postgrad(?:uate)?|academic)\s+discipline\b|^discipline$|^subject$", "field_of_study"),
    (r"(expected |anticipated )?grad(uation)? date|graduat\w* (month|year|date)|when do you graduate|what year (?:did\s+or\s+will|did|will|do)\s+you\s+graduate|year (?:did|will|do)\s+you\s+graduate|year of graduation", "graduation_month_year"),
    (r"^(secondary|high) ?school ?/ ?college|secondary school|high school|sixth form|a[- ]level school", "secondary_school"),
    (r"(current|most recent)? ?(school|university|institution) ?(name)?$|^school$|^university(?!\s*(?:/\s*college)?\s*subject)", "school"),
    (r"^(highest )?(level of )?education|qualification level|highest qualification|^(current )?(academic )?degree( type| level)?$|^(?:your\s+)?degree(?!\s+classification)", "degree"),
    (r"overall result|\bgpa\b|^result$|predicted grade|degree classification|^grade", "grade"),
    (r"linkedin", "linkedin"),
    (r"^website|portfolio|github", "website"),
    (r"pronoun", "pronouns"),
    (r"start date|available to start|available from|availability", "available_from"),
    (r"^(how|where) did you (hear|find|learn)|^source\b", "heard_about"),
    (r"where did you (complete|study|obtain|earn)\b.{0,30}degree", "school"),
]

NAMES = {key: name for key, name, _, _ in TYPES}
EXAMPLES = {key: examples for key, _, _, examples in TYPES}
_LABELS = {key: label for key, _, label, _ in TYPES}
FORM_FIELDS = [(key, _LABELS[key]) for key in FORM_ORDER]

# ---------------------------------------------------------------- answers fixed by the facts
# Types with no box on the About me page: what they answer.
FIXED = {"worked_here": "No", "lives_here": "Yes", "student": "No", "over_18": "Yes", "has_diploma": "Yes"}

# Checked in order, before the right-to-work lookup. Patterns are matched on the lower-case question.
TOPICS = [(re.compile(p), k) for p, k in [
    # not a box asking for a phone number that mentions texts
    (r"^(?!.*\bnumber\b).*(\b(sms|text messag\w*|whatsapp)\b.{0,40}\b(consent|updates|opt)|\b(consent|opt[- ]?in|receive|updates)\b.{0,60}\b(sms|text messag\w*|whatsapp)\b)", "sms_updates"),
    (r"^(?!.*\b(current|previous|last)\b).*(\b(salary|compensation|pay) (expectations?|requirements?)\b|\b(expected|desired) (salary|compensation|pay)\b)", "salary_expectation"),
    (r"^(?!.*\b(number|car|vehicle)\b).*(\b(have|hold|possess)\b.{0,30}\bdriv(ing|er'?s)[- ]licen[cs]e|^(full |valid )?(uk )?driving licen[cs]e\b)", "driving_licence"),
    (r"community background|community to which you belong", "ni_community"),
    (r"^sex\b|^(what is )?your sex\b|\bindicate your sex\b", "gender"),
    (r"non[- ]?compet|non[- ]?solicit|restrictive covenant|garden(ing)?[- ]leave", "non_compete"),
    (r"notice period|period of notice", "notice_period"),
    (r"under[- ]?represented (group|background)", "diversity_groups"),
    (r"gender (identity )?(the )?same|assigned at birth|registered at birth", "cisgender"),
    (r"\btransgender\b|\bidentify as trans\b", "transgender"),
    (r"neuro[- ]?diver", "neurodivergent"),
    (r"\breasonable adjustments?\b|\b(require|need)\b.{0,40}\b(adjustments?|accommodations?)\b", "reasonable_adjustments"),
    (r"\blgbt", "lgbt"),
    (r"\bhispanic\b|\blatin[aox]\b", "hispanic"),
    (r"veteran|armed forces|served in the military", "veteran"),
    (r"free school meals", "free_school_meals"),
    (r"type of (secondary |high )?school|school (did )?you attend\w*.{0,60}\b(11|16)\b", "school_type"),
    (r"(occupation|job|work)\b.{0,60}\b(household earner|parent)|(household earner|parent).{0,60}\boccupation", "main_household_earner_occupation"),
    (r"first (generation|in your (\w+ )?family).{0,60}(univers|higher ed|college)", "first_in_family_at_university"),
    # What the applicant's parents studied is not stored: this keeps it from reading as the applicant's own.
    (r"(education|qualification|degree)\b.{0,80}\b(parent|guardian)s?\b|\b(parent|guardian)s?\b.{0,80}\b(education|degree|qualification)",
     "parent_education"),
    (r"parental status|do you have (any )?children|are you a parent\b", "parental_status"),
    (r"caring responsib|\bcarer\b|care ?giv", "caring_responsibilities"),
    (r"criminal (record|conviction|offence)|\bconvicted\b|unspent conviction", "criminal_record"),
    (r"conflicts? of interest|\brelated to\b.{0,60}\b(employee|client|anyone|someone)|(relative|family member)s?\b.{0,60}\b(work|employ)",
     "conflicts_of_interest"),
    (r"religio|\bfaith\b|belief system", "religion"),
    (r"marital|are you married|civil partnership", "marital_status"),
    (r"\bage (range|group|band|bracket)\b|\b(your )?(current )?age\b\??\*?$|what is your (current )?age|how old are you|^age\b", "age"),
    (r"\b(over|at least|aged)\b.{0,20}\b1[68]\b|\b1[68]\b.{0,10}\b(or (over|above|older)|years (of age )?or (over|older))", "over_18"),
    (r"high school diploma|\bged\b", "has_diploma"),
    (r"^\W*are you (currently )?(a )?(full[- ]time )?(student|studying|enrolled)", "student"),
    (r"full[- ]time or part[- ]time|work(ing)? (type|pattern) (are you|preference)|preferred (work )?(hours|type of work)|^(work|employment) type", "hours"),
    (r"(level|proficiency)\b.{0,30}\benglish\b|\benglish\b.{0,30}\b(level|proficiency)|english (your )?(first|native)", "english_level"),
    (r"\b(fluent|fluency|proficien\w*|speak|command of)\b.{0,60}\b(english|french|spanish|italian|german|mandarin|cantonese|arabic|portuguese|dutch|japanese|korean|russian|polish|hindi)\b",
     "language_skill"),
    (r"(which|what) languages|languages? (do you speak|spoken|you speak)|languages.{0,30}\bfluent|\bspeak\b.{0,40}\blanguages|^(additional )?languages\b", "languages"),
    (r"(interview|consent).{0,60}record|record(ed|ing)?\b.{0,60}(interview|consent)|\btranscri|ai note", "recording_and_ai_consent"),
    (r"talent (pool|community|network)|future (opportunit\w+|roles?|vacanc\w+|positions?)|contact me (about|regarding|with) (future |other )?(job|role|opportunit|vacanc)", "talent_pool"),
    (r"preferred (method of )?(contact|communication)", "preferred_contact"),
    (r"visa type|type of visa|which visa", "visa_type"),
    (r"relocat", "relocation"),
    (r"(willing|able|comfortable|happy|prepared|open)\b.{0,30}\btravel\b|travel (requirement|up to)", "travel_for_work"),
    (r"(do|are) you (currently )?(live|living|reside|residing|based|located)\b(?!\s+with\b)|\bbased in\b.{0,20}\b(gmt|uk time)", "lives_here"),
    (r"in[- ](the |our )?([a-z]+ )?office|office (requirement|location|days|attendance)|\bhybrid\b|on[- ]?site|in[- ]person|days (per|a|each) week|\bcommut|work from (our|the) .{0,30}office",
     "office_days"),
]]

# A choice list that shows what is being asked, whatever the question says.
_OPTIONS = [(k, [re.compile(p, re.I) for p in ps]) for k, ps in [
    ("pronouns", [r"^he\s*/\s*him", r"^she\s*/\s*her"]),
    ("gender", [r"^(male|man)\b", r"^(female|woman)\b"]),
    ("sexual_orientation", [r"^(heterosexual|straight)", r"^bisexual|^gay"]),
    ("ethnicity", [r"^white\b|^caucasian", r"\bblack\b", r"\basian\b"]),
    ("veteran", [r"\bveteran\b", r"\bnot\b"]),
    ("worked_here", [r"\bi have never (worked|been employed)\b"]),
]]

_PLACES_UK = re.compile(r"\b(london|uk|u\.k\.|united kingdom|england|britain)\b", re.I)


def topic_of(label, options):
    """The TOPICS (or choice-list) type of a question, or None."""
    for key, patterns in _OPTIONS:
        if options and all(any(p.search(o.strip()) for o in options) for p in patterns):
            return key
    low = " ".join(label.lower().split())
    for pattern, key in TOPICS:
        if pattern.search(low):
            return key
    return None


_AWAY = re.compile(r"\b(manchester|birmingham|leeds|bristol|edinburgh|glasgow|cardiff|belfast|cambridge|oxford|reading|"
                   r"theale|cheltenham|stockport|newcastle|sheffield|liverpool|nottingham|brighton|southampton|milton keynes|"
                   r"northern ireland)\b", re.I)


def near_home(label, region, job_region, job_location=""):
    """Whether an office / where-you-live question is about London or the UK as a whole.

    region and job_region are places.region of the question and the job. A named place that is
    London or the whole UK (Manchester, New York) is not, and neither is a job whose own location is
    elsewhere in the UK.
    """
    if re.search(r"\blondon\b", label, re.I):
        return True
    if _AWAY.search(label):
        return False
    if _PLACES_UK.search(label):
        return True
    if job_location and not re.search(r"london|remote|^\s*(united kingdom|uk)\s*$", job_location, re.I):
        return False
    return not region and job_region in ("", "uk")


def _employers():
    """Names in me/cv.json that would mean "yes, I have worked here"."""
    try:
        cv = json.loads((Path(__file__).resolve().parent / "me" / "cv.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    names = []
    for section in cv.get("sections", []):
        if section.get("title") != "Experience":
            continue
        for entry in section.get("entries", section.get("items", [])):
            org = (entry.get("org") or "").lower()
            names += re.findall(r"\(([^)]+)\)", org)
            first = re.sub(r"[^a-z]", "", org.split(" ")[0])
            if len(first) >= 4 and first != "institut":
                names.append(first)
    return names


def about_this_employer(label, company):
    """True only when a worked-here question is plainly about this employer and it is not on the CV."""
    low = re.sub(r"[^a-z0-9]", "", label.lower())
    comp = re.sub(r"[^a-z0-9]", "", (company or "").lower())
    head = re.split(r"[^a-z0-9]+", (company or "").lower())[0]
    if re.search(r"\b(client|partner|competitor|government|public sector)s?\b", label, re.I):
        return False
    if any(re.sub(r"[^a-z0-9]", "", n) in low + comp for n in _employers()):
        return False
    named = bool(comp and comp in low) or (len(head) >= 4 and head in low)
    return named or bool(re.search(r"\b(us|our|here|this (company|firm|organi[sz]ation)|subsidiar\w+ or affiliat\w+|affiliat\w+ compan\w+)\b", label, re.I))


def age_on(date_of_birth, today=None):
    """Age from a DD/MM/YYYY (or YYYY-MM-DD) date of birth, or None."""
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            born = datetime.datetime.strptime((date_of_birth or "").strip(), fmt).date()
        except ValueError:
            continue
        today = today or datetime.date.today()
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return None


def _age_band(age, option):
    low = option.lower()
    nums = [int(n) for n in re.findall(r"\d{2}", low)]
    if not nums:
        return False
    if len(nums) >= 2:
        return nums[0] <= age <= nums[1]
    if re.search(r"under|younger|below", low):
        return age < nums[0] or (age == nums[0] and "younger" in low)
    if re.search(r"\+|over|older|above", low):
        return age >= nums[0]
    return False


_NEGATED = re.compile(r"\b(not|disagree|decline|don'?t|opt out|no)\b")
_AGREE = r"^(yes|i consent|i agree|i confirm|i acknowledge|i accept|i understand|i have read|acknowledged?|confirm(ed)?|consent|agree|accept|continue)\b"

# (type, answer in lower case) -> patterns on the choice, best first.
CHOICES = {
    ("ni_community", "neither"): [r"\bneither\b|\bnot a member of either\b"],
    ("veteran", "no"): [r"\bnot a (protected )?veteran\b|\bnot a veteran\b|^no\b.*\bveteran\b"],
    ("disability", "no"): [r"\b(do not|don't) have (a )?disability|^no\b.*disab"],
    ("ethnicity", "white - british"): [
        r"^british$|\bwhite\b.{0,3}british\b|^white\b.*\b(english|welsh)\b.*\bbritish\b",
        r"^white( or)? (european|caucasian)|^white european descent|^white$|^caucasian$|^white\s*\(.*\bbritish\b"],
    ("religion", "no religion (atheist)"): [r"^(no religion|no faith|none\b|atheis)|\bno religion\b"],
    ("marital_status", "single"): [r"^single\b|^never married", r"^no\b"],
    ("school_type", "independent / fee-paying school (no bursary)"): [
        r"\b(independent|fee[- ]paying)\b.*\b(no|without) (a )?bursary", r"\b(independent|fee[- ]paying|private)\b(?!.*\b(with a bursary|means))"],
    ("main_household_earner_occupation", "senior, middle or junior managers or administrators"): [
        r"^senior, middle or junior managers"],
    ("parental_status", "no children"): [r"^no children|^no$|^none\b"],
    ("diversity_groups", "none of the above"): [r"^none\b", r"^no\b"],
    ("notice_period", "none"): [r"^(none|no notice)\b|^(available )?(immediately|now)\b|^0( weeks?| months?)?$|^immediate"],
    ("available_from", "as soon as possible"): [r"^(as soon as possible|asap|immediately|immediate|available (immediately|now))\b"],
    ("hours", "full-time"): [r"^full[- ]?time\b"],
    ("english_level", "native"): [r"^native\b|mother tongue", r"^fluent\b"],
    ("recording_and_ai_consent", "yes"): [_AGREE, r"\bai\b.*\bnotes?\b"],
    ("heard_about", "online job board"): [r"^(online )?job ?boards?$", r"^(?!.*\b(university|campus|student)\b).*(\bjob ?boards?\b|\bonline job\b)", r"^other$"],
    ("degree", "bachelor's degree"): [r"^(undergraduate|bachelor'?s?( degree)?|degree)$"],
    ("grade", "first class honours"): [r"^(first|1st)\b|\bfirst[- ]class\b"],
    ("city", "london"): [r"^(greater )?london\b", r"^(the )?(united kingdom|uk)$", r"^other$"],
    ("visa_type", "british citizen"): [r"\bn ?/ ?a\b|^not applicable|\bbritish citizen\b|\bno visa\b"],
}


def pick(key, value, options):
    """The choice that states `value` for this type, or None. Only ever one that fits exactly one tier."""
    if not options or value is None:
        return None
    if len(options) == 1 and str(options[0]) == "1":        # a single tick box
        return "1" if str(value).lower() == "yes" else None
    for o in options:
        if o.strip().lower() == str(value).strip().lower():
            return o
    if key == "age":
        hits = [o for o in options if str(value).isdigit() and _age_band(int(value), o)]
        return hits[0] if len(hits) == 1 else None
    if key == "graduation_month_year":
        year = str(value)[-4:]
        hits = [o for o in options if o.strip() == year]
        return hits[0] if len(hits) == 1 else None
    if key == "languages":
        spoken = [w.strip().lower() for w in str(value).split(";") if w.strip()]
        hits = [o for o in options if o.strip().lower() in spoken]
        return ";".join(hits) or None
    low = str(value).strip().lower()
    tiers = CHOICES.get((key, low))
    if tiers is None and low == "yes":
        tiers = [_AGREE]
    if tiers is None and low == "no":
        tiers = [r"^no\b", r"\bnever\b|\bi have not\b|\bi am not\b|^not related\b|^not applicable\b|^none\b"]
    for tier in tiers or []:
        hits = [o for o in options if re.search(tier, " ".join(o.lower().replace("’", "'").split()))]
        if low == "yes" and tier == _AGREE:
            hits = [o for o in hits if not _NEGATED.search(o.lower())]
        if hits:
            if key == "heard_about" and len(hits) > 1:      # a preference list: try the next one down
                continue
            return hits[0] if len(hits) == 1 else None
    return None


# ---------------------------------------------------------------- right to work worded as a status
_VISA_HOLDER = re.compile(
    r"\b(temporar\w*|time[- ]limited|student|graduate|dependa\w+|expir\w+|unknown|not sure|do not have|don't have|"
    r"not authori\w+|no current work rights|outside|relocat\w+|present employer|tied to|another company|settlement|"
    r"settled|overseas|refugee|asylum|spousal|ancestry)\b|\b(have|hold) (a |an )?(current |valid )*(work(ing)? )?(visa|work permit)\b")
_NO_SPONSOR = re.compile(r"\b(without the need for|no need for|do not|does not|don't|will not|won't|not|without)( currently| any| employer)*( requir\w*| need\w*)?( any| employer)* (visa )?sponsor\w*"
                         r"|\b(do not|does not|don't|will not|won't|not)( currently)? (requir|need)\w*")
_STATUS = {
    # British and French: needs no sponsorship in the UK or EU.
    "citizen": [r"\b(british|uk)\b.*\b(citizen|national)\b|\b(citizen|national)\b.*\b(british|uk)\b|\bbritish/irish\b.*passport",
                r"\bcitizens?\b|\bnationality\b|\bnationals?\b|\bpassport holder",
                r"nosponsor|\bunlimited (right|work)|\blegal right to work|\bright to work in\b|\bpermanent (right|work authori)|"
                r"\bauthori[sz]ed to work\b.*\b(any employer|permanent)|\balready (has|have) (permanent|the right)",
                r"\bunrestricted\b|\bwithout (any )?restrictions?\b",
                r"\b(authori[sz]ed|eligible|entitled) to work\b",
                r"^yes\b"],
    "sponsor": [r"\b(requir|need)\w*\b.*\b(sponsor\w*|visa)\b|\bsponsorship\b"],
}


def is_status_list(options):
    """Choices that describe someone's work status."""
    hits = [o for o in options if re.search(r"sponsor|visa|right to work|citizen|authori[sz]|work permit", o, re.I)]
    return len(hits) >= 2 or (len(options) <= 3 and len(hits) >= 1 and any(re.search(r"citizen|authori[sz]|right to work", o, re.I) for o in hits))


def pick_status(needs_sponsorship, options, answer=None):
    """The work-status choice that is true: a UK/EU citizen, or someone who needs sponsorship."""
    texts = [" ".join(o.lower().replace("’", "'").split()) for o in options]
    if needs_sponsorship:
        pool = [(o, t) for o, t in zip(options, texts) if not re.search(r"\b(do not|does not|don't|will not|won't|without|no,)\b", t)]
        tiers = _STATUS["sponsor"]
    else:
        pool = [(o, _NO_SPONSOR.sub(" nosponsor ", t)) for o, t in zip(options, texts) if not _VISA_HOLDER.search(t)]
        pool = [(o, t) for o, t in pool if not re.search(r"\b(requir|need)\w*\b.*\b(sponsor\w*|visa|support)\b|\bsponsored\b|^no,? (i )?(don't|do not) confirm", t)]
        tiers = _STATUS["citizen"]
    for tier in tiers:
        if tier == r"^yes\b" and (answer or "").lower() != "yes":
            continue
        hits = [o for o, t in pool if re.search(tier, t)]
        if hits:
            return hits[0] if len(hits) == 1 else None
    return None
