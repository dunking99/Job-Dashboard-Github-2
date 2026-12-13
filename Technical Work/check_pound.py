import urllib.request
from bs4 import BeautifulSoup

url = "https://www.prospects.ac.uk/browse-graduate-jobs/all-sectors/all-locations"
headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

req = urllib.request.Request(url, headers=headers)
with urllib.request.urlopen(req, timeout=10) as resp:
    raw_bytes = resp.read()
    charset = resp.headers.get_content_charset() or "utf-8"
    print("Detected charset:", charset)
    # Check byte sequence around 35,000
    idx = raw_bytes.find(b"35,000")
    if idx != -1:
        snippet = raw_bytes[idx-15:idx+15]
        print("Raw bytes around 35,000:", snippet)
        print("Decoded utf-8 with replace:", snippet.decode("utf-8", errors="replace"))
        print("Decoded cp1252 / latin1:", snippet.decode("latin1"))
