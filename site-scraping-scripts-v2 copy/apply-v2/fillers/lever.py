"""Lever (jobs.lever.co). Public form: question list read from the plain apply page HTML; one page; never submits."""
import html
import re

from . import engine
from ._http import get_text, q

NAME, ACCOUNT = "Lever", False
ONE_PAGE = True


def form_url(url):
    m = re.search(r"(https://jobs\.(?:eu\.)?lever\.co/[^/]+/[0-9a-f-]{36})", url or "")
    return m.group(1) + "/apply" if m else url


def _txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def read(job):
    page, final = get_text(form_url(job["url"]))
    if not page:
        return {"state": "gone", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": []}
    out, pos = [], 0
    for block in re.split(r'<li class="application-question', page)[1:]:
        block = block.split("</li>", 1)[0] if "<ul" not in block else block[:6000]
        lab = re.search(r'class="application-label[^"]*">(.*?)</div>', block, re.S)
        label = _txt(lab.group(1)) if lab else ""
        req = "required" in (lab.group(1) if lab else "") or " required" in block[:800]
        label = label.replace("✱", "").strip()
        names = re.findall(r'<(input|textarea|select)[^>]*?name="([^"]+)"[^>]*?(?:type="([^"]+)")?', block)
        if not names:
            continue
        tag, name, typ = names[0]
        typ = typ or ("text" if tag == "input" else tag)
        if "type=\"radio\"" in block or "type=\"checkbox\"" in block:
            opts = [_txt(x) for x in re.findall(r'type="(?:radio|checkbox)"[^>]*>\s*<span[^>]*>(.*?)</span>', block, re.S)]
            kind = "multichoice" if 'type="checkbox"' in block else "choice"
        elif tag == "select":
            opts = [_txt(x) for x in re.findall(r"<option[^>]*>(.*?)</option>", block, re.S) if _txt(x) and not _txt(x).lower().startswith("select")]
            kind = "choice"
        elif typ == "file" or 'type="file"' in block[:1500]:
            opts, kind, name = [], "file", "resume"
        elif tag == "textarea":
            opts, kind = [], "written"
        else:
            opts, kind = [], "text"
        pos += 1
        out.append(q(pos, name, label or name, kind, req, opts))
    return {"state": "read", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": out}


def start(page, ctx):
    if not page.url.rstrip("/").endswith("/apply"):
        engine.click_text(page, r"^apply for this job$", 4000)
        page.wait_for_timeout(1500)
