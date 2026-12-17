"""Which work-rights region a question or a job location points to.

region() returns 'uk', 'eu', 'us', 'other', 'mixed' (more than one set of rules applies) or '' (none named).
UK and EU together count as 'uk': the applicant can work in both.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from uk_filter import CITY_FOREIGN, FOREIGN_RE, FULL_POSTCODE, UK_RE  # noqa: E402

EU_RE = re.compile(r"\b(eu|blue card|european union|europe|schengen|austria|belgium|bulgaria|croatia|cyprus|czech republic|czechia|"
                   r"denmark|estonia|finland|france|germany|deutschland|greece|hungary|ireland|italy|latvia|lithuania|"
                   r"luxembourg|malta|netherlands|poland|portugal|romania|slovakia|slovenia|spain|sweden|"
                   r"amsterdam|athens|barcelona|berlin|brussels|bucharest|budapest|copenhagen|dublin|hamburg|helsinki|"
                   r"krakow|lisbon|lisboa|ljubljana|madrid|milan|munich|paris|prague|rome|sofia|stockholm|vienna|warsaw)\b")
US_RE = re.compile(r"\b(united states(?: of america)?|usa|h-?1b|nonimmigrant|new jersey|new mexico|new york|nyc|san francisco|los angeles|boston|"
                   r"chicago|seattle|austin|dallas|houston|denver|atlanta|miami|philadelphia|phoenix|san diego|san jose|"
                   r"washington,? d\.?c|california|texas|florida|massachusetts|illinois|colorado|virginia)\b")
# Upper case only, so that the pronoun "us" and words like "in" or "or" are not states.
US_CAPS_RE = re.compile(r"(?<![A-Za-z])(?:US(?![A-Za-z])|SF(?![A-Za-z]))|,\s*(?:AL|AK|AZ|AR|CA|CO|CT|DC|FL|GA|HI|IA|ID|"
                        r"IL|IN|KS|KY|LA|MA|MD|ME|MI|MN|MO|MS|MT|NC|ND|NE|NH|NJ|NM|NV|NY|OH|OK|OR|PA|RI|SC|SD|TN|TX|"
                        r"UT|VA|VT|WA|WI|WV|WY)\b")
US_PRONOUN_RE = re.compile(r"\b(?:for|with|join|tell|contact|about|email)\s+US\b", re.I)
OTHER_RE = re.compile(r"\b(apac|emea|latam|toronto|vancouver|montreal|sydney|melbourne|bangalore|bengaluru|mumbai|"
                      r"delhi|hyderabad|pune|manila|tel aviv|sao paulo|mexico city)\b")
UK_CITY_RE = re.compile(r"\b(london|manchester|birmingham|leeds|bristol|edinburgh|glasgow|cardiff|belfast|cambridge|"
                        r"oxford|reading)\b")


def regions(text):
    text = re.sub(r"(?i)\bu\.k\.?", "UK", re.sub(r"(?i)\bu\.s\.(?:a\.?)?", "US", text or ""))
    text = US_PRONOUN_RE.sub(" ", text)
    low = re.sub(r"\bnew (?:south wales|england)\b", " other-place australia ", text.lower())
    found = set()
    low, american = re.subn(r"\b(?:new jersey|jersey city)\b", " ", low)   # not the Channel Island
    if american:
        found.add("us")
    if UK_RE.search(low) or FULL_POSTCODE.search(low) or "british" in low or "tier 2" in low:
        found.add("uk")
    low = UK_RE.sub(" ", low)                       # so that "Northern Ireland" is not Ireland
    if US_RE.search(low) or US_CAPS_RE.search(text):
        found.add("us")
    if EU_RE.search(low):
        found.add("eu")
    rest = US_RE.sub(" ", EU_RE.sub(" ", low))
    if OTHER_RE.search(rest) or FOREIGN_RE.search(rest) or any(c in rest for c in CITY_FOREIGN):
        found.add("other")
    if UK_CITY_RE.search(low):                      # "London; New York" and "Cambridge, MA" are both mixed
        found.add("uk")
    return found


def region(text):
    found = regions(text)
    if not found:
        return ""
    if found <= {"uk", "eu"}:
        return "uk" if "uk" in found else "eu"
    return found.pop() if len(found) == 1 else "mixed"
