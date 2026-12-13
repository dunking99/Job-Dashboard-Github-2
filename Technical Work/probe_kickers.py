import urllib.request
from bs4 import BeautifulSoup
import re

url = "https://www.prospects.ac.uk/browse-graduate-jobs/all-sectors/all-locations"
headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

req = urllib.request.Request(url, headers=headers)
with urllib.request.urlopen(req, timeout=10) as resp:
    html = resp.read().decode("utf-8", errors="ignore")

soup = BeautifulSoup(html, "html.parser")
main = soup.find("main") or soup.body

# Month regex for start dates (e.g. September 2027, Sep 2027, 2027, etc.)
MONTHS_PATTERN = r"(?:(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+20\d\d|20\d\d)"

for li in main.find_all("li"):
    title_tag = li.find(class_=re.compile(r"title", re.I)) or li.find(["h3", "h4"])
    meta_ul = li.find(class_=re.compile(r"meta", re.I))
    if title_tag and meta_ul:
        t = title_tag.get_text(strip=True)
        m = [item.get_text(strip=True) for item in meta_ul.find_all("li")]
        if "mazars" in "".join(m).lower() or re.search(r"202\d", t):
            company = m[0] if len(m) > 0 else ""
            loc = m[1] if len(m) > 1 else ""
            sal = m[2] if len(m) > 2 else ""
            print(f"Title: '{t}' | Co: '{company}' | Loc: '{loc}' | Sal: '{sal}'")
