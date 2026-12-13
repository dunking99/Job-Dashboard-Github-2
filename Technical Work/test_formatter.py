import re

MONTHS = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
SEASONS = r"(?:Spring|Summer|Autumn|Fall|Winter)"
YEAR = r"20\d\d"

# Match dates like: September 2027, Summer 2027, Sep 2027, 2027
DATE_PATTERN = re.compile(
    rf"\b(?:(?:{MONTHS}|{SEASONS})[a-z]*\.?\s+{YEAR}|{YEAR})\b",
    re.IGNORECASE
)

def clean_title_and_extract_date(raw_title, company="", location="", salary=""):
    title = raw_title.strip()
    start_date = None

    # 1. Look for Start Date (often separated by hyphens or at the end)
    # E.g. " - September 2027" or " - Summer 2027"
    # Check trailing or hyphen-delimited segments
    segments = [s.strip() for s in re.split(r"\s*[-–—]\s*", title) if s.strip()]
    cleaned_segments = []
    
    for seg in segments:
        # Check if segment is purely or predominantly a date
        m = DATE_PATTERN.search(seg)
        # If the entire segment is a date or "Month Year" / "Season Year" / "Year"
        if m and (len(seg) <= len(m.group(0)) + 4):
            start_date = m.group(0).strip()
            continue

        # Check if segment matches location
        if location and location.strip():
            loc_clean = location.strip().lower()
            seg_lower = seg.lower()
            if seg_lower == loc_clean or seg_lower in loc_clean.split(",")[0].strip():
                continue

        # Check if segment matches company
        if company and company.strip():
            comp_clean = company.strip().lower()
            seg_lower = seg.lower()
            if seg_lower == comp_clean:
                continue

        cleaned_segments.append(seg)

    clean_title = " - ".join(cleaned_segments).strip()
    
    # If no date was found in segments, check if date is embedded at the end of the clean_title
    if not start_date:
        m = DATE_PATTERN.search(clean_title)
        if m:
            # Check if it's near the end, e.g. "Solicitor Apprenticeship 2027"
            # If so, extract it
            end_match = re.search(rf"\s*[-–—]?\s*({DATE_PATTERN.pattern})\s*$", clean_title, re.IGNORECASE)
            if end_match:
                start_date = end_match.group(1).strip()
                clean_title = clean_title[:end_match.start()].strip()

    # Also remove location if it still appears at the end of clean_title e.g. "Management Programme - London"
    if location and location.strip():
        loc_escaped = re.escape(location.strip().split(",")[0].strip())
        clean_title = re.sub(rf"\s*[-–—]\s*{loc_escaped}\s*$", "", clean_title, flags=re.IGNORECASE).strip()

    # Tidy up any trailing/leading hyphens
    clean_title = re.sub(r"^[-–—\s]+|[-–—\s]+$", "", clean_title).strip()
    clean_title = re.sub(r"\s*[-–—]\s*[-–—]\s*", " - ", clean_title)

    return clean_title, start_date

def format_line(job_type, raw_title, company, location, salary):
    clean_title, start_date = clean_title_and_extract_date(raw_title, company, location, salary)
    parts = [job_type or "Graduate Job", clean_title, company, location]
    if start_date:
        parts.append(start_date)
    parts.append(salary or "Competitive salary")
    return " - ".join(str(p).strip() for p in parts if str(p).strip())

# Test cases
test_cases = [
    ("GRADUATE SCHEME", "Retail Operations Graduate Management Programme - London", "Lidl GB Ltd", "London", "Over £37,001"),
    ("WORK EXPERIENCE", "Japan Graduate Experience", "TravelGrad", "Japan", "Competitive salary"),
    ("GRADUATE SCHEME", "Audit - Industry & Services - Graduate - Manchester - September 2027", "Forvis Mazars", "Manchester", "Competitive salary"),
    ("APPRENTICESHIP", "Solicitor Apprenticeship 2027 - London", "Dentons", "London", "£31,000"),
    ("APPRENTICESHIP", "Solicitor Apprenticeship 2027 - Milton Keynes", "Dentons", "Milton Keynes", "£28,500"),
    ("GRADUATE SCHEME", "Business Development Graduate - Birmingham - Summer 2027", "KEYENCE", "Birmingham", "£33,000"),
    ("GRADUATE SCHEME", "Financial Planning Graduate Trainee -  Milton Keynes - September 2027", "Forvis Mazars", "Milton Keynes", "Competitive salary"),
    ("GRADUATE JOB", "Sales Account Executive", "Pepsico", "Reading", "from £35,000"),
]

for jt, rt, comp, loc, sal in test_cases:
    print(format_line(jt.title(), rt, comp, loc, sal))
