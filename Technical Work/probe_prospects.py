import urllib.request
from bs4 import BeautifulSoup
import re

url = "https://www.prospects.ac.uk/browse-graduate-jobs/all-sectors/all-locations"
headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

req = urllib.request.Request(url, headers=headers)
with urllib.request.urlopen(req, timeout=10) as resp:
    html = resp.read().decode("utf-8", errors="ignore")

soup = BeautifulSoup(html, "html.parser")
link = soup.find("a", href="/graduate-jobs/sales-account-executive-2707530")
if link:
    parent = link.find_parent("li") or link.find_parent("article") or link.find_parent("div")
    print("Parent tag:", parent.name, "Class:", parent.get("class"))
    print("Parent HTML:\n", parent.prettify()[:1000])
