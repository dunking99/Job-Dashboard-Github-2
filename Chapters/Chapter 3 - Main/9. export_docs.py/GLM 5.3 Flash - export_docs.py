"""
=====================================================================
PIECE 3.9  -  CHAPTER 3: TAILORING
REQUIREMENT: write the CV and cover letter out to Word (.docx) and plain text
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python export_docs.py --demo     |     python export_docs.py --selftest
Depends on: nothing (it reads a CV structure / letter structure handed to it)
Reads:      nothing        Writes: .docx and .txt files in a folder you give it
Install:    pip install python-docx
=====================================================================
ATS-friendly rules used here: one column, no tables, no text boxes, no images,
no headers or footers holding content, standard heading names, a plain font
(Arial 11 pt), 2 cm margins, real bullet list styles, dates pushed right with a
tab stop (not a table), the name as the first line, no hidden text, no comments.
A file is only written for an approved version, unless --allow-draft is passed.
"""

import datetime
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.shared import Cm, Pt

FONT = "Arial"
FONT_SIZE = Pt(11)
MARGIN = Cm(2)
TAB_POSITION = Cm(17)          # A4 (21 cm) minus two 2 cm margins
MAX_NAME_LENGTH = 80


# ---------------------------------------------------------------------------
# File names
# ---------------------------------------------------------------------------
def safe_filename(text, max_length=MAX_NAME_LENGTH):
    """Keep only letters, numbers, dash and underscore. Everything else becomes '_'."""
    text = re.sub(r"[^A-Za-z0-9._-]+", "_", str(text or "")).strip("_")
    text = re.sub(r"_+", "_", text)
    return text[:max_length].strip("_")


def build_filename(personal, job, kind, when=None):
    """YYYY-MM-DD_Company_Role_CV.docx  (or _CoverLetter)."""
    day = (when or datetime.date.today()).isoformat()
    company = safe_filename(job.get("company", "_unknown_").replace(" ", "_"))
    role = safe_filename(job.get("title", "_unknown_").replace(" ", "_"))
    suffix = "CV" if kind == "cv" else "CoverLetter"
    return "%s_%s_%s_%s.docx" % (day, company, role, suffix)


def unique_path(path):
    """Never overwrite: if the file exists, add _v2, _v3 and so on."""
    path = Path(path)
    if not path.exists():
        return path
    n = 2
    while True:
        candidate = path.with_name("%s_v%d%s" % (path.stem, n, path.suffix))
        if not candidate.exists():
            return candidate
        n += 1


# ---------------------------------------------------------------------------
# Shared paragraph helpers
# ---------------------------------------------------------------------------
def _setup(doc):
    for section in doc.sections:
        section.left_margin = MARGIN
        section.right_margin = MARGIN
        section.top_margin = MARGIN
        section.bottom_margin = MARGIN
    style = doc.styles["Normal"]
    style.font.name = FONT
    style.font.size = FONT_SIZE
    return doc


def _heading(doc, text):
    p = doc.add_paragraph(text, style="Heading 1")
    for run in p.runs:
        run.font.name = FONT
        run.font.size = Pt(12)
        run.font.bold = True
    return p


def _dated_line(doc, left, right):
    """One line with the date pushed to the right margin by a tab stop, not a table."""
    p = doc.add_paragraph()
    p.add_run(str(left or ""))
    if right:
        p.add_run("\t" + str(right))
    p.paragraph_format.tab_stops.add_tab_stop(TAB_POSITION, WD_TAB_ALIGNMENT.RIGHT)
    return p


def _bullet(doc, text):
    return doc.add_paragraph(str(text or ""), style="List Bullet")


def _plain(doc, text):
    return doc.add_paragraph(str(text or ""))


# ---------------------------------------------------------------------------
# CV
# ---------------------------------------------------------------------------
def export_cv_docx(cv, path, allow_draft=False):
    """Write the CV structure to a .docx file. Returns the real path used."""
    if not allow_draft and not cv.get("approved"):
        raise PermissionError("this CV has not been approved. Approve it first, or pass "
                              "allow_draft=True / --allow-draft on purpose.")
    doc = _setup(Document())
    header = cv.get("header", {})
    _plain(doc, header.get("name", "_unknown_"))
    contact = " | ".join([x for x in [header.get("location", ""), header.get("email", ""),
                                      header.get("phone", "")] if x])
    if contact:
        _plain(doc, contact)
    for link in header.get("links", []):
        if link.get("url"):
            _plain(doc, "%s: %s" % (link.get("label", "link"), link["url"]))

    for section in cv.get("sections", []):
        _heading(doc, section.get("heading", ""))
        for entry in section.get("entries", []):
            title = entry.get("title", "")
            meta = entry.get("meta", "")
            left = " - ".join([x for x in [title, meta] if x])
            _dated_line(doc, left, entry.get("date", ""))
            for bullet in entry.get("bullets", []):
                _bullet(doc, bullet.get("text", ""))

    props = doc.core_properties
    props.title = property_title(cv, cv.get("job", {}))
    props.author = header.get("name", "")
    props.comments = ""
    path = unique_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    return path


def property_title(cv, job):
    """'Name - CV - Company - Role'."""
    name = cv.get("header", {}).get("name", "_unknown_")
    return "%s - CV - %s - %s" % (name, job.get("company", "_unknown_"), job.get("title", "_unknown_"))


def export_letter_docx(letter, personal, job, path, allow_draft=False):
    """Write the covering letter structure to a .docx file."""
    if not allow_draft and not letter.get("approved"):
        raise PermissionError("this covering letter has not been approved. Approve it first, or "
                              "pass allow_draft=True / --allow-draft on purpose.")
    doc = _setup(Document())
    _plain(doc, personal.get("name", "_unknown_"))
    _plain(doc, " | ".join([x for x in [personal.get("location", ""), personal.get("email", ""),
                                        personal.get("phone", "")] if x]))
    _plain(doc, "")
    _plain(doc, datetime.date.today().strftime("%d %B %Y"))
    _plain(doc, "")
    _plain(doc, job.get("company", "_unknown_"))
    _plain(doc, "")
    _plain(doc, letter.get("address", "Dear Hiring Manager"))
    for paragraph in letter.get("paragraphs", []):
        if paragraph.get("text"):
            _plain(doc, paragraph["text"])
            _plain(doc, "")
    _plain(doc, "Yours sincerely,")
    _plain(doc, personal.get("name", "_unknown_"))

    props = doc.core_properties
    props.title = "%s - Cover letter - %s - %s" % (personal.get("name", "_unknown_"),
                                                   job.get("company", "_unknown_"),
                                                   job.get("title", "_unknown_"))
    props.author = personal.get("name", "")
    props.comments = ""
    path = unique_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    return path


# ---------------------------------------------------------------------------
# Plain text
# ---------------------------------------------------------------------------
def export_text(cv, path=None):
    """The same CV as plain text (what an ATS sees first)."""
    lines = []
    header = cv.get("header", {})
    lines.append(header.get("name", "_unknown_"))
    lines.append(" | ".join([x for x in [header.get("location", ""), header.get("email", ""),
                                         header.get("phone", "")] if x]))
    for section in cv.get("sections", []):
        lines.append("")
        lines.append(section.get("heading", "").upper())
        for entry in section.get("entries", []):
            lines.append(" - ".join([x for x in [entry.get("title", ""), entry.get("meta", "")] if x])
                         + (("   " + entry["date"]) if entry.get("date") else ""))
            for bullet in entry.get("bullets", []):
                lines.append("  - " + bullet.get("text", ""))
    text = "\n".join(lines).rstrip() + "\n"
    if path:
        path = unique_path(Path(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return text


def export_letter_text(letter, personal, job, path=None):
    lines = [personal.get("name", "_unknown_"), "", letter.get("address", "Dear Hiring Manager"), ""]
    for paragraph in letter.get("paragraphs", []):
        if paragraph.get("text"):
            lines.append(paragraph["text"])
            lines.append("")
    lines += ["Yours sincerely,", personal.get("name", "_unknown_")]
    text = "\n".join(lines).rstrip() + "\n"
    if path:
        path = unique_path(Path(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------------------
# Reading a .docx back (used by the demo and the self-test, and useful to you)
# ---------------------------------------------------------------------------
def read_docx(path):
    """Return (list of paragraph texts, list of heading texts, list of bullet texts, tables)."""
    doc = Document(str(path))
    paragraphs, headings, bullets = [], [], []
    for p in doc.paragraphs:
        if not p.text.strip():
            continue
        paragraphs.append(p.text)
        if p.style.name.startswith("Heading"):
            headings.append(p.text)
        elif p.style.name.startswith("List Bullet"):
            bullets.append(p.text)
    return paragraphs, headings, bullets, doc.tables


# ---------------------------------------------------------------------------
# Demo data (fake)
# ---------------------------------------------------------------------------
DEMO_CV = {
    "label": "DRAFT",
    "approved": True,
    "header": {"name": "Alex Example", "location": "London", "email": "alex@example.invalid",
               "phone": "07700 900000", "links": []},
    "sections": [
        {"heading": "Education", "entries": [
            {"title": "BA Politics and Economics", "meta": "Example University (2:1 (predicted))",
             "date": "2024-09 - 2027-06", "entry_id": "edu1",
             "bullets": [{"text": "Dissertation on central bank independence.", "fact_ids": ["edu1.f1"]}]}]},
        {"heading": "Experience", "entries": [
            {"title": "Summer Intern", "meta": "Example Think Tank", "date": "2025-06 - 2025-08",
             "entry_id": "exp1",
             "bullets": [{"text": "Drafted 3 policy briefs on housing for a 12-person research team.",
                          "fact_ids": ["exp1.f1"]}]}]},
        {"heading": "Skills", "entries": [
            {"title": "", "meta": "", "date": "", "entry_id": "skills",
             "bullets": [{"text": "Excel - evidence: Built an Excel model comparing programmes.",
                          "fact_ids": ["exp1.f2"]}]}]},
    ],
}
DEMO_LETTER = {
    "label": "DRAFT", "approved": True, "address": "Dear Hiring Manager",
    "paragraphs": [
        {"kind": "opening", "text": "I am applying for the Graduate Analyst role at Example Bank.",
         "fact_ids": ["exp1.f1"]},
        {"kind": "evidence1", "text": "At Example Think Tank I drafted 3 policy briefs on housing.",
         "fact_ids": ["exp1.f1"]},
    ],
}
DEMO_PERSONAL = {"name": "Alex Example", "email": "alex@example.invalid", "phone": "07700 900000",
                 "location": "London"}
DEMO_JOB = {"company": "Example Bank", "title": "Graduate Analyst"}


def demo():
    out = Path(__file__).resolve().parent / "out"
    out.mkdir(exist_ok=True)
    print("PIECE 3.9 - demo. Writes fake files into %s\n" % out)

    name = build_filename(DEMO_PERSONAL, DEMO_JOB, "cv")
    print("File name built from the fake data: %s" % name)
    cv_path = export_cv_docx(DEMO_CV, out / name)
    print("Wrote %s" % cv_path)
    again = export_cv_docx(DEMO_CV, out / name)
    print("Exported the same CV again, so the second file is %s (never overwriting)" % again.name)

    letter_path = export_letter_docx(DEMO_LETTER, DEMO_PERSONAL, DEMO_JOB,
                                     out / build_filename(DEMO_PERSONAL, DEMO_JOB, "cover_letter"))
    print("Wrote %s" % letter_path)
    txt_path = out / (Path(name).stem + ".txt")
    export_text(DEMO_CV, txt_path)
    print("Wrote %s" % txt_path)

    print("\n--- CV read back from the .docx ---")
    paragraphs, headings, bullets, tables = read_docx(cv_path)
    for line in paragraphs:
        print("  " + line)
    print("headings: %s" % headings)
    print("bullets: %d, tables: %d" % (len(bullets), len(tables)))
    doc = Document(str(cv_path))
    print("document title property: %s" % doc.core_properties.title)
    print("document author property: %s" % doc.core_properties.author)

    print("\n--- Trying to export an unapproved CV (must refuse) ---")
    blocked = dict(DEMO_CV); blocked["approved"] = False
    try:
        export_cv_docx(blocked, out / "blocked.docx")
        print("ERROR: it should have refused")
    except PermissionError as exc:
        print("Refused, as it should: %s" % exc)
    print("\nExported with allow_draft=True on purpose: %s"
          % export_cv_docx(blocked, out / "blocked.docx", allow_draft=True).name)


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest():
    import json
    tmp = Path(__file__).resolve().parent / "_p39_tmp"
    tmp.mkdir(exist_ok=True)
    cv = json.loads(json.dumps(DEMO_CV))
    letter = json.loads(json.dumps(DEMO_LETTER))

    # 1 the file name follows the pattern and keeps only safe characters
    name = build_filename(DEMO_PERSONAL, DEMO_JOB, "cv", when=datetime.date(2026, 3, 1))
    assert name == "2026-03-01_Example_Bank_Graduate_Analyst_CV.docx", "check 1: %s" % name
    nasty = safe_filename('Example: Bank/Graduate*Analyst?<>|"')
    assert not re.search(r'[\\/:*?"<>|]', nasty), "check 1b: %s" % nasty
    assert len(safe_filename("x" * 500)) <= MAX_NAME_LENGTH, "check 1c"
    # 2 the CV is written and can be read back
    path = export_cv_docx(cv, tmp / name)
    assert path.exists(), "check 2"
    paragraphs, headings, bullets, tables = read_docx(path)
    # 3 no tables at all
    assert tables == [], "check 3: %d table(s)" % len(tables)
    # 4 bullets use a real list style
    assert bullets and "Drafted 3 policy briefs on housing for a 12-person research team." in bullets, "check 4"
    # 5 heading order matches the CV structure
    assert headings == ["Education", "Experience", "Skills"], "check 5: %s" % headings
    # 6 the name is the first line
    assert paragraphs[0] == "Alex Example", "check 6: %r" % paragraphs[0]
    # 7 document properties
    doc = Document(str(path))
    assert doc.core_properties.title == "Alex Example - CV - Example Bank - Graduate Analyst", "check 7"
    assert doc.core_properties.author == "Alex Example", "check 7b"
    # 8 never overwrite: the second export gets _v2
    path2 = export_cv_docx(cv, tmp / name)
    assert path2.stem.endswith("_v2"), "check 8: %s" % path2.name
    assert path2 != path, "check 8b"
    # 9 an unapproved CV is refused, and allowed only on purpose
    cv["approved"] = False
    try:
        export_cv_docx(cv, tmp / "drafty.docx")
        raise AssertionError("check 9: an unapproved CV was exported")
    except PermissionError:
        pass
    forced = export_cv_docx(cv, tmp / "drafty.docx", allow_draft=True)
    assert forced.exists(), "check 9b"
    _, _, _, _ = read_docx(forced)
    forced_text = "\n".join(read_docx(forced)[0])
    assert "DRAFT" not in forced_text, "check 9c: no watermark belongs inside the file"
    # 10 the plain text version carries the same bullets
    text = export_text(cv)
    assert "Drafted 3 policy briefs on housing for a 12-person research team." in text, "check 10"
    assert "EDUCATION" in text and "SKILLS" in text, "check 10b"
    # 11 the letter is written and readable
    lpath = export_letter_docx(letter, DEMO_PERSONAL, DEMO_JOB,
                               tmp / "2026-03-01_Example_Bank_Graduate_Analyst_CoverLetter.docx")
    lparas, lheads, lbullets, ltables = read_docx(lpath)
    assert ltables == [], "check 11: %d" % len(ltables)
    assert any("Dear Hiring Manager" in p for p in lparas), "check 11b"
    assert any("Graduate Analyst role at Example Bank" in p for p in lparas), "check 11c"
    ltext = export_letter_text(letter, DEMO_PERSONAL, DEMO_JOB)
    assert "Yours sincerely" in ltext and "Alex Example" in ltext, "check 11d"
    # 12 an unapproved letter is refused too
    letter["approved"] = False
    try:
        export_letter_docx(letter, DEMO_PERSONAL, DEMO_JOB, tmp / "draftletter.docx")
        raise AssertionError("check 12: an unapproved letter was exported")
    except PermissionError:
        pass
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--allow-draft" in sys.argv:
        DEMO_CV["approved"] = True
        DEMO_LETTER["approved"] = True
        print("--allow-draft was passed, so draft files may be written on purpose.")
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print(__doc__)
        print("Use --demo or --selftest. This piece has no page.")
