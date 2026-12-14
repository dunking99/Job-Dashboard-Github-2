"""One layout -> HTML -> PDF, and the same layout -> .docx. Also: finding Chrome, counting pages, reading the files back as text.
The preview shown to the user IS the PDF made here (or, with no Chrome, the very HTML the PDF would be made from)."""
import html as _html
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as xesc

from . import core

CSS = """
@page{size:A4;margin:0}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{font-family:"Charter","Georgia","Times New Roman",serif;color:#1d1d1f;font-size:%(fs)spt;line-height:1.28;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.page{width:210mm;padding:12mm 14mm 10mm;background:#fff;margin:0 auto;overflow-wrap:anywhere}
h1{font-size:2.05em;font-weight:700;letter-spacing:.01em;margin:0;text-align:center;line-height:1.15}
.contact{text-align:center;font-size:.93em;margin:3px 0 7px;color:#333}
.contact span+span:before{content:"  \\00b7  ";color:#888;white-space:pre}
.summary{margin:0 0 4px;text-align:left}
h2{font-size:1.02em;font-weight:700;text-transform:uppercase;letter-spacing:.09em;margin:8px 0 3px;padding-bottom:1.5px;border-bottom:.8px solid #1d1d1f}
.item{margin:0 0 4px;break-inside:avoid}
.row{display:flex;justify-content:space-between;gap:12px}
.org{font-weight:700}
.place,.dates{white-space:nowrap;text-align:right}
.role{font-style:italic}
ul{margin:1px 0 0;padding-left:15px}
li{margin:0 0 1px;text-align:left}
.skills p{margin:0 0 2px}
.skills b{font-weight:700}
"""


def render_html(layout, font_pt=None):
    e = _html.escape
    fs = font_pt or layout.get("font") or 10.5
    h = layout["header"]
    contact = [h.get(k) for k in ("location", "phone", "email", "linkedin") if h.get(k)]
    out = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{e(h.get('name') or 'CV')}</title>",
           f"<style>{CSS % {'fs': fs}}</style></head><body><div class='page'>",
           f"<h1>{e(h.get('name', ''))}</h1>",
           "<div class='contact'>" + "".join(f"<span>{e(c)}</span>" for c in contact) + "</div>"]
    if layout.get("summary"):
        out.append(f"<p class='summary'>{e(layout['summary'])}</p>")
    for sec in layout["sections"]:
        if not sec["items"]:
            continue
        out.append(f"<h2>{e(sec['title'])}</h2>")
        for it in sec["items"]:                           # every item gets the same two rows, so two roles at one employer look alike
            out.append("<div class='item'><div class='row'>"
                       f"<span class='org'>{e(it['org'])}</span><span class='place'>{e(it['place'])}</span></div>"
                       f"<div class='row'><span class='role'>{e(it['role'])}</span><span class='dates'>{e(it['dates'])}</span></div>")
            if it["bullets"]:
                out.append("<ul>" + "".join(f"<li>{e(b)}</li>" for b in it["bullets"]) + "</ul>")
            out.append("</div>")
    if layout["skills"]:
        out.append("<h2>Skills</h2><div class='skills'>")
        out += [f"<p><b>{e(s['label'])}:</b> {e(s['text'])}</p>" if s["label"] else f"<p>{e(s['text'])}</p>" for s in layout["skills"]]
        out.append("</div>")
    out.append("</div></body></html>")
    return "\n".join(out)


# ------------------------------------------------------------------ Chrome and PDF
def find_chrome():
    cands = [os.environ.get("CVLAB_CHROME"), os.environ.get("CHROME_PATH"), os.environ.get("DESK_CHROME"),
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Chromium.app/Contents/MacOS/Chromium",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        cands.append(shutil.which(n))
    home = Path.home() / ".cache" / "ms-playwright"          # only present where Playwright has been installed
    if home.exists():
        cands += sorted(str(p) for p in home.glob("chromium-*/chrome-linux*/chrome"))
        cands += sorted(str(p) for p in home.glob("chromium_headless_shell-*/chrome-headless-shell-linux*/chrome-headless-shell"))
    for c in cands:
        if c and os.path.exists(c) and os.access(c, os.X_OK):
            return c
    return None


def pdf_pages(data):
    n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))
    if n:
        return n
    m = re.findall(rb"/Count\s+(\d+)", data)
    return max(map(int, m)) if m else 0


def html_to_pdf(html_text, timeout=60):
    """-> PDF bytes. Raises RuntimeError with a plain reason (no Chrome, too slow, no file made)."""
    chrome = find_chrome()
    if not chrome:
        raise RuntimeError("Chrome was not found. Set CVLAB_CHROME to its path, or install Google Chrome.")
    tmp = Path(tempfile.mkdtemp(prefix="cvlab_pdf_"))
    try:
        (tmp / "cv.html").write_text(html_text, encoding="utf-8")
        last = ""
        for extra in ([], ["--no-sandbox"]):
            out = tmp / "cv.pdf"
            cmd = [chrome, "--headless=new" if "headless-shell" not in chrome else "--headless", "--disable-gpu", "--no-first-run",
                   "--no-default-browser-check", f"--user-data-dir={tmp / 'profile'}", "--no-pdf-header-footer", f"--print-to-pdf={out}",
                   *extra, (tmp / "cv.html").as_uri()]
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                raise RuntimeError(f"Chrome took longer than {timeout} seconds to make the PDF and was stopped.")
            if out.exists() and out.stat().st_size > 500:
                return out.read_bytes()
            last = (r.stderr or "")[-300:]
        raise RuntimeError("Chrome made no PDF. " + last)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ docx (standard library only)
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _x(s):
    return xesc(_BAD_XML.sub("", s or ""))


def _run(text, bold=False, italic=False, size=None):
    pr = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + (f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>' if size else "")
    return f'<w:r>{"<w:rPr>" + pr + "</w:rPr>" if pr else ""}<w:t xml:space="preserve">{_x(text)}</w:t></w:r>'


def _tab():
    return "<w:r><w:tab/></w:r>"


def render_docx(layout):
    fs = int(round((layout.get("font") or 10.5) * 2))
    right = 11906 - 2 * 794                                 # A4 width minus 14 mm margins, in twentieths of a point
    h = layout["header"]
    body = []

    def p(inner, ppr=""):
        body.append(f"<w:p><w:pPr>{ppr}</w:pPr>{inner}</w:p>")
    tabs = f'<w:tabs><w:tab w:val="right" w:pos="{right}"/></w:tabs>'
    p(_run(h.get("name", ""), bold=True, size=fs * 2), '<w:jc w:val="center"/><w:spacing w:after="0"/>')
    contact = "  ·  ".join(x for x in (h.get(k) for k in ("location", "phone", "email", "linkedin")) if x)
    p(_run(contact, size=fs - 1), '<w:jc w:val="center"/><w:spacing w:after="100"/>')
    if layout.get("summary"):
        p(_run(layout["summary"]), '<w:spacing w:after="60"/>')
    for sec in layout["sections"]:
        if not sec["items"]:
            continue
        p(_run(sec["title"].upper(), bold=True), '<w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="1D1D1F"/></w:pBdr><w:spacing w:before="140" w:after="50"/>')
        for it in sec["items"]:
            p(_run(it["org"], bold=True) + _tab() + _run(it["place"]), tabs + '<w:keepNext/><w:spacing w:after="0"/>')
            p(_run(it["role"], italic=True) + _tab() + _run(it["dates"]), tabs + '<w:keepNext/><w:spacing w:after="0"/>')
            for b in it["bullets"]:
                p(_run(b), '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:spacing w:after="10"/>')
    if layout["skills"]:
        p(_run("SKILLS", bold=True), '<w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="1D1D1F"/></w:pBdr><w:spacing w:before="140" w:after="50"/>')
        for s in layout["skills"]:
            p((_run(s["label"] + ": ", bold=True) if s["label"] else "") + _run(s["text"]), '<w:spacing w:after="20"/>')
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{W}"><w:body>' + "".join(body) +
           '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="680" w:right="794" w:bottom="567" w:left="794" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr></w:body></w:document>')
    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="{W}"><w:docDefaults><w:rPrDefault><w:rPr>'
              f'<w:rFonts w:ascii="Georgia" w:hAnsi="Georgia" w:cs="Georgia"/><w:sz w:val="{fs}"/><w:szCs w:val="{fs}"/></w:rPr></w:rPrDefault>'
              f'<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="252" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
              f'<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>')
    numbering = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:numbering xmlns:w="{W}"><w:abstractNum w:abstractNumId="0">'
                 '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/>'
                 '<w:pPr><w:ind w:left="300" w:hanging="220"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
             '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/></Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in (("[Content_Types].xml", ct), ("_rels/.rels", rels), ("word/document.xml", doc), ("word/styles.xml", styles),
                           ("word/numbering.xml", numbering), ("word/_rels/document.xml.rels", drels)):
            zi = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))     # fixed time: the same layout gives the same bytes
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data.encode("utf-8"))
    return buf.getvalue()


def docx_text(data):
    """Paragraph texts in order (tab = a tab character). Raises ValueError if the file is not a valid docx / its XML is broken."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if n.endswith(".xml") or n.endswith(".rels"):
                    ET.fromstring(z.read(n))                 # every part must be well-formed XML
            root = ET.fromstring(z.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as ex:
        raise ValueError(f"not a valid .docx: {ex}")
    out = []
    for para in root.iter(f"{{{W}}}p"):
        s = ""
        for r in para.iter(f"{{{W}}}r"):                   # runs only: tab STOP definitions in the paragraph properties are not text
            for el in r:
                if el.tag == f"{{{W}}}t":
                    s += el.text or ""
                elif el.tag == f"{{{W}}}tab":
                    s += "\t"
        out.append(s)
    return out


# ------------------------------------------------------------------ reading a PDF back (no PDF library needed)
def _cmap(data):
    m = {}
    for blk in re.findall(rb"beginbfchar(.*?)endbfchar", data, re.S):
        for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
            m[int(a, 16)] = bytes.fromhex(b.decode()).decode("utf-16-be", "replace")
    for blk in re.findall(rb"beginbfrange(.*?)endbfrange", data, re.S):
        for a, b, rest in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<[0-9A-Fa-f]+>|\[[^\]]*\])", blk):
            lo, hi = int(a, 16), int(b, 16)
            if rest.startswith(b"["):
                for i, h in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", rest)):
                    m[lo + i] = bytes.fromhex(h.decode()).decode("utf-16-be", "replace")
            else:
                base = int(rest.strip(b"<>"), 16)
                for i in range(hi - lo + 1):
                    m[lo + i] = chr(base + i)
    return m


def pdf_text(data):
    """Best-effort text of a PDF made by Chrome, in the order it was drawn. Returns '' when it cannot be read (then the check says 'not checked')."""
    objs = {}
    for m in re.finditer(rb"(?<!\d)(\d+) 0 obj(.*?)endobj", data, re.S):
        objs[int(m.group(1))] = m.group(2)

    def stream(body):
        m = re.search(rb"stream\r?\n(.*?)\r?\nendstream", body, re.S)
        if not m:
            return b""
        raw = m.group(1)
        if b"FlateDecode" in body[:m.start()]:
            try:
                return zlib.decompress(raw)
            except zlib.error:
                return b""
        return raw
    cmaps = {}
    for n, b in objs.items():
        mt = re.search(rb"/ToUnicode\s+(\d+) 0 R", b)
        if mt and b"/Type0" in b or (mt and b"/Font" in b):
            cmaps[n] = _cmap(stream(objs.get(int(mt.group(1)), b"")))
    pages = [(n, b) for n, b in sorted(objs.items()) if re.search(rb"/Type\s*/Page(?![a-zA-Z])", b)]
    out = []
    for n, body in pages:
        res = body
        mr = re.search(rb"/Resources\s+(\d+) 0 R", body)
        if mr:
            res = objs.get(int(mr.group(1)), b"")
        fonts = {}
        mf = re.search(rb"/Font\s*(\d+ 0 R|<<(.*?)>>)", res, re.S)
        if mf:
            fb = mf.group(2) if mf.group(2) is not None else objs.get(int(mf.group(1).split()[0]), b"")
            for nm, ref in re.findall(rb"/([A-Za-z0-9_.+-]+)\s+(\d+) 0 R", fb):
                fonts[nm.decode()] = cmaps.get(int(ref), {})
        mc = re.search(rb"/Contents\s*(\[[^\]]*\]|\d+ 0 R)", body)
        refs = [int(x) for x in re.findall(rb"(\d+) 0 R", mc.group(1))] if mc else []
        content = b"\n".join(stream(objs.get(r, b"")) for r in refs)
        cur, last_y, line = {}, None, ""
        tok = re.compile(rb"/([A-Za-z0-9_.+-]+)\s+[-\d.]+\s+Tf|\[((?:[^\]\\]|\\.)*)\]\s*TJ|<([0-9A-Fa-f]*)>\s*Tj|\(((?:[^)\\]|\\.)*)\)\s*Tj|"
                         rb"([-\d.]+)\s+([-\d.]+)\s+Td|[-\d.]+\s+[-\d.]+\s+[-\d.]+\s+[-\d.]+\s+([-\d.]+)\s+([-\d.]+)\s+Tm|\bET\b")
        for m in tok.finditer(content):
            if m.group(1):
                cur = fonts.get(m.group(1).decode(), {})
            elif m.group(2) is not None or m.group(3) is not None:
                chunks = re.findall(rb"<([0-9A-Fa-f]*)>", m.group(2)) if m.group(2) is not None else [m.group(3)]
                for h in chunks:
                    for i in range(0, len(h) - 3, 4):
                        line += cur.get(int(h[i:i + 4], 16), "")
            elif m.group(4) is not None:
                line += m.group(4).decode("latin-1")
            elif m.group(5) is not None or m.group(8) is not None:
                y = float(m.group(6) or m.group(8))
                if last_y is None or abs(y - last_y) > 0.5 or m.group(8) is not None:
                    if line:
                        out.append(line)
                    line = ""
                last_y = y
            else:
                if line:
                    out.append(line)
                line = ""
        if line:
            out.append(line)
    return "\n".join(out)


def pdf_text_any(data):
    """Our own reader first; a PDF library or pdftotext if one happens to be installed. -> (text, how)"""
    t = pdf_text(data)
    if len(t.strip()) > 50:
        return t, "built-in reader"
    try:
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages), "pypdf"
    except Exception:
        pass
    exe = shutil.which("pdftotext")
    if exe:
        try:
            r = subprocess.run([exe, "-layout", "-", "-"], input=data, capture_output=True, timeout=30)
            return r.stdout.decode("utf-8", "replace"), "pdftotext"
        except Exception:
            pass
    return "", "none"


def _flat(s):
    s = unicodedata.normalize("NFKC", s or "").replace("\u2019", "'").replace("\u2018", "'")
    return re.sub(r"\s+", "", s)


def readable_check(layout, text, label):
    """Every statement whole, in reading order; header first; each job's org, place, role, dates in order inside the job's block.
    -> {'label', 'ok', 'problems': [...]}"""
    flat = _flat(text)
    problems, pos = [], 0
    seq = [("name", layout["header"].get("name", ""))]
    seq += [("summary", layout.get("summary", ""))] if layout.get("summary") else []
    for sec in layout["sections"]:
        for it in sec["items"]:
            for k in ("org", "place", "role", "dates"):
                if it[k]:
                    seq.append((f"{sec['title']}: {k} of {it['org']}", it[k]))
            seq += [(f"bullet under {it['org']}", b) for b in it["bullets"]]
    for s in layout["skills"]:
        seq.append(("skills line", (s["label"] + ":" if s["label"] else "") + s["text"]))
    for what, want in seq:
        w = _flat(want)
        if not w:
            continue
        i = flat.find(w, pos)
        if i < 0:
            if w in flat:
                problems.append(f"out of order: {what}: {want[:60]!r}")
            else:
                problems.append(f"missing or broken: {what}: {want[:60]!r}")
        else:
            pos = i + len(w)
    return {"label": label, "ok": not problems, "problems": problems[:12]}
