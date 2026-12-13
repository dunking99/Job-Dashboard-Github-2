"""
=====================================================================
PIECE 3.9  -  CHAPTER 3: Tailoring
REQUIREMENT: Write the CV and cover letter to Word (.docx) and plain text.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python export_docs.py --demo     |     python export_docs.py --selftest
Depends on: python-docx  (install: pip install python-docx)
=====================================================================
ATS-friendly rules (see brief):
- Single column, no tables / text boxes / images / headers/footers used for content.
- Plain font: Arial or Calibri 10-11pt. Margins ~2cm.
- Bullets use Word list style (not just '-' characters).
- Dates right-aligned using a tab stop at the right margin.
- Name is the very first line.
- Document properties: title "Name - CV - Company - Role", author = my name.
- Filenames: YYYY-MM-DD_Company_Role_CV.docx (unsafe chars removed, length capped).
- Never overwrites: append _v2, _v3 ...
- DRAFT watermark is NOT added. Files are only written for approved versions unless --allow-draft.
"""
from __future__ import annotations
import json, argparse, re, datetime
from pathlib import Path
from typing import Optional, Any

try:
    from docx import Document
    from docx.shared import Pt, Cm, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError:  # pragma: no cover
    Document = None  # type: ignore


FONT = "Calibri"
FONT_SIZE = Pt(11)
MARGIN = Cm(2)
DATE_TAB_POSITION = Cm(17)  # right margin for A4 with 2cm margins

UNSAFE_FILENAME = re.compile(r"[^\w\-]+", re.UNICODE)


# ---------- Helpers ----------
def safe_name_piece(s: str, maxlen: int = 40) -> str:
    s = (s or "").strip()
    s = UNSAFE_FILENAME.sub("_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if len(s) > maxlen:
        s = s[:maxlen].rstrip("_")
    return s or "unknown"


def build_filename(kind: str, company: str, role: str, date: Optional[str] = None,
                   suffix: str = ".docx") -> str:
    d = date or datetime.date.today().isoformat()
    return f"{d}_{safe_name_piece(company)}_{safe_name_piece(role)}_{kind}{suffix}"


def next_free_path(target: Path) -> Path:
    """If target exists, append _v2, _v3 before the suffix."""
    if not target.exists():
        return target
    stem = target.stem
    suffix = target.suffix
    parent = target.parent
    n = 2
    while True:
        cand = parent / f"{stem}_v{n}{suffix}"
        if not cand.exists():
            return cand
        n += 1


def _set_margins(section):
    section.top_margin = MARGIN
    section.bottom_margin = MARGIN
    section.left_margin = MARGIN
    section.right_margin = MARGIN


def _set_doc_props(doc: Document, title: str, author: str) -> None:
    doc.core_properties.title = title
    doc.core_properties.author = author
    doc.core_properties.subject = "Tailored job application document"


def _add_right_tab(paragraph):
    """Add a right-aligned tab stop at DATE_TAB_POSITION."""
    tab_stops = paragraph.paragraph_format.tab_stops
    tab_stops.add_tab_stop(DATE_TAB_POSITION, WD_TAB_ALIGNMENT.RIGHT)


def _add_bullet(doc, text: str):
    p = doc.add_paragraph(style="List Bullet")
    run = p.add_run(text)
    run.font.name = FONT
    run.font.size = FONT_SIZE
    return p


def _ensure_style(doc: Document, style_name: str):
    # Make sure the given style exists; python-docx provides "List Bullet" by default, but just in case.
    try:
        return doc.styles[style_name]
    except KeyError:
        return None


# ---------- CV export ----------
def export_cv_docx(cv: dict, path: str | Path, *, approved: bool = True,
                   company: str = "", role: str = "", allow_draft: bool = False) -> Path:
    if Document is None:
        raise RuntimeError("python-docx not installed. Run: pip install python-docx")
    if not approved and not allow_draft:
        raise RuntimeError("Refusing to export an un-approved CV without --allow-draft.")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out = next_free_path(out)

    doc = Document()
    _ensure_style(doc, "List Bullet")
    for sec in doc.sections:
        _set_margins(sec)
    # Set base font
    style = doc.styles["Normal"]
    style.font.name = FONT
    style.font.size = FONT_SIZE

    pers_name = cv.get("header", {}).get("name", "")
    _set_doc_props(doc, f"{pers_name} - CV - {company} - {role}", pers_name)

    # Name as first line
    name_p = doc.add_paragraph()
    r = name_p.add_run(pers_name)
    r.bold = True
    r.font.size = Pt(16)
    r.font.name = FONT

    # Contact line
    h = cv.get("header", {})
    contact_parts = []
    if h.get("location"): contact_parts.append(h["location"])
    if h.get("phone"): contact_parts.append(h["phone"])
    if h.get("email"): contact_parts.append(h["email"])
    for link in h.get("links", []):
        if link.get("url"):
            contact_parts.append(link["url"])
    cp = doc.add_paragraph()
    cp_run = cp.add_run(" | ".join(contact_parts))
    cp_run.font.size = Pt(10)
    cp_run.font.name = FONT

    # Sections
    for sec in cv.get("sections", []):
        doc.add_paragraph()  # small gap
        head = doc.add_paragraph()
        hr = head.add_run(sec.get("name", "").upper())
        hr.bold = True
        hr.font.size = Pt(12)
        hr.font.name = FONT

        # Entries (education/experience etc.)
        for entry in sec.get("entries", []):
            p = doc.add_paragraph()
            _add_right_tab(p)
            org_run = p.add_run(entry.get("org", ""))
            org_run.bold = True
            org_run.font.name = FONT
            org_run.font.size = FONT_SIZE
            if entry.get("title"):
                title_run = p.add_run(f", {entry['title']}")
                title_run.italic = True
                title_run.font.name = FONT
                title_run.font.size = FONT_SIZE
            if entry.get("grade"):
                grade_run = p.add_run(f" ({entry['grade']})")
                grade_run.font.name = FONT
                grade_run.font.size = FONT_SIZE
            if entry.get("dates"):
                date_run = p.add_run("\t" + entry["dates"])
                date_run.font.name = FONT
                date_run.font.size = FONT_SIZE
            for b in entry.get("bullets", []):
                _add_bullet(doc, b["text"])

        # Flat bullet lists (skills/languages)
        for b in sec.get("bullets", []):
            _add_bullet(doc, b["text"])

    doc.save(str(out))
    return out


# ---------- Letter export ----------
def export_letter_docx(letter: dict, personal: dict, job: dict, path: str | Path,
                       *, approved: bool = True, allow_draft: bool = False) -> Path:
    if Document is None:
        raise RuntimeError("python-docx not installed. Run: pip install python-docx")
    if not approved and not allow_draft:
        raise RuntimeError("Refusing to export an un-approved cover letter without --allow-draft.")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out = next_free_path(out)

    doc = Document()
    for sec in doc.sections:
        _set_margins(sec)
    style = doc.styles["Normal"]
    style.font.name = FONT
    style.font.size = FONT_SIZE

    name = personal.get("name", "")
    _set_doc_props(doc, f"{name} - Cover letter - {job.get('company','')} - {job.get('title','')}", name)

    # Header-ish: name at top left
    np = doc.add_paragraph()
    nr = np.add_run(name)
    nr.bold = True
    nr.font.size = Pt(13)
    nr.font.name = FONT

    contact_parts = []
    if personal.get("location"): contact_parts.append(personal["location"])
    if personal.get("email"): contact_parts.append(personal["email"])
    if personal.get("phone"): contact_parts.append(personal["phone"])
    cp = doc.add_paragraph()
    cp.add_run(" | ".join(contact_parts)).font.size = Pt(10)

    doc.add_paragraph()
    date_p = doc.add_paragraph(datetime.date.today().strftime("%d %B %Y"))
    doc.add_paragraph()

    # Recipient
    if job.get("company"):
        doc.add_paragraph(job["company"])
    if job.get("hiring_manager"):
        doc.add_paragraph(job["hiring_manager"])
    doc.add_paragraph()

    # Body: full text already composed (with salutation, paragraphs, sign-off)
    for para in letter.get("full_text", "").split("\n"):
        p = doc.add_paragraph()
        run = p.add_run(para)
        run.font.name = FONT
        run.font.size = FONT_SIZE

    doc.save(str(out))
    return out


# ---------- Plain text export ----------
def export_cv_text(cv: dict) -> str:
    lines = []
    h = cv.get("header", {})
    lines.append(h.get("name", ""))
    contact = []
    if h.get("location"): contact.append(h["location"])
    if h.get("phone"): contact.append(h["phone"])
    if h.get("email"): contact.append(h["email"])
    for lk in h.get("links", []):
        if lk.get("url"): contact.append(lk["url"])
    lines.append(" | ".join(contact))
    lines.append("")
    for sec in cv.get("sections", []):
        lines.append(sec["name"].upper())
        for entry in sec.get("entries", []):
            head = entry.get("org","")
            if entry.get("title"): head += f", {entry['title']}"
            if entry.get("grade"): head += f" ({entry['grade']})"
            if entry.get("dates"): head += f"\t{entry['dates']}"
            lines.append(head)
            for b in entry.get("bullets", []):
                lines.append(f"  - {b['text']}")
        for b in sec.get("bullets", []):
            lines.append(f"  - {b['text']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def export_letter_text(letter: dict) -> str:
    return letter.get("full_text", "") + "\n"


# ---------- Demo/Selftest ----------
SAMPLE_CV = {
    "header": {"name": "Alex Example", "email": "alex@example.invalid",
               "phone": "07700 900123", "location": "London", "links": []},
    "sections": [
        {"name": "Education", "key": "education",
         "entries": [{"id": "edu1", "org": "Example University", "title": "BA Politics and Economics",
                      "grade": "2:1 (predicted)", "dates": "2024-09 - 2027-06",
                      "bullets": [{"text": "Dissertation on central bank independence.",
                                   "fact_ids": ["edu1.f1"], "checked_ok": True, "notes": []}]}],
         "bullets": []},
        {"name": "Experience", "key": "experience",
         "entries": [
             {"id": "exp1", "org": "Example Think Tank", "title": "Summer Intern",
              "dates": "2025-06 - 2025-08",
              "bullets": [{"text": "Drafted 3 policy briefs on housing for a 12-person team.",
                           "fact_ids": ["exp1.f1"], "checked_ok": True, "notes": []},
                          {"text": "Analysed survey data in Excel.",
                           "fact_ids": ["exp1.f2"], "checked_ok": True, "notes": []}]},
         ],
         "bullets": []},
        {"name": "Skills", "key": "skills", "entries": [],
         "bullets": [{"text": "Excel", "fact_ids": ["exp1.f2"], "checked_ok": True, "notes": []}]},
        {"name": "Languages", "key": "languages", "entries": [],
         "bullets": [{"text": "French - B2", "fact_ids": [], "checked_ok": True, "notes": []}]},
    ],
    "label": "DRAFT",
}
SAMPLE_LETTER = {
    "full_text": (
        "Dear Hiring Manager,\n\n"
        "I am writing to apply for the Graduate Policy Analyst role at Example Employer.\n\n"
        "At Example Think Tank I drafted 3 policy briefs on housing for a 12-person team.\n\n"
        "I analysed survey data in Excel.\n\n"
        "I would welcome the chance to discuss my application.\n\n"
        "Yours sincerely,\nAlex Example"
    ),
}
SAMPLE_PERSONAL = {"name": "Alex Example", "email": "alex@example.invalid",
                   "phone": "07700 900123", "location": "London", "links": []}
SAMPLE_JOB = {"title": "Graduate Policy Analyst", "company": "Example Employer"}


def run_demo():
    out_dir = Path(__file__).parent / "out"
    out_dir.mkdir(exist_ok=True)
    fn_cv = build_filename("CV", SAMPLE_JOB["company"], SAMPLE_JOB["title"])
    p_cv = export_cv_docx(SAMPLE_CV, out_dir / fn_cv, approved=True,
                          company=SAMPLE_JOB["company"], role=SAMPLE_JOB["title"], allow_draft=True)
    print(f"[demo] wrote CV: {p_cv}")
    fn_letter = build_filename("CoverLetter", SAMPLE_JOB["company"], SAMPLE_JOB["title"])
    p_letter = export_letter_docx(SAMPLE_LETTER, SAMPLE_PERSONAL, SAMPLE_JOB, out_dir / fn_letter,
                                  approved=True, allow_draft=True)
    print(f"[demo] wrote letter: {p_letter}")
    # Also write text versions and read back
    txt_cv = export_cv_text(SAMPLE_CV)
    (out_dir / (p_cv.stem + ".txt")).write_text(txt_cv, encoding="utf-8")
    txt_letter = export_letter_text(SAMPLE_LETTER)
    (out_dir / (p_letter.stem + ".txt")).write_text(txt_letter, encoding="utf-8")
    # Read back docx content via python-docx to prove it
    doc = Document(str(p_cv))
    all_text = "\n".join(par.text for par in doc.paragraphs)
    print("\n=== CV text (from docx) ===")
    print(all_text[:1500])
    doc2 = Document(str(p_letter))
    print("\n=== Letter text (from docx) ===")
    print("\n".join(p.text for p in doc2.paragraphs)[:1200])
    print("\n[demo] ok")


def run_selftest():
    import tempfile
    from docx import Document as _D
    out_dir = Path(tempfile.mkdtemp())

    # 1. File naming and collision
    fn = build_filename("CV", "Global Bank, Ltd.", "Graduate Analyst")
    assert fn.endswith("_CV.docx")
    assert "Global_Bank" in fn
    # unsafe chars replaced
    assert "," not in fn

    # 2. Next free path increments
    base = out_dir / "test_cv.docx"
    p1 = next_free_path(base)
    assert p1 == base
    p1.write_text("x")
    p2 = next_free_path(base)
    assert p2.name == "test_cv_v2.docx"
    p2.write_text("x")
    p3 = next_free_path(base)
    assert p3.name == "test_cv_v3.docx"

    # 3. CV export writes a docx we can re-open
    p_cv = export_cv_docx(SAMPLE_CV, out_dir / "cv.docx", approved=True,
                          company="Example Employer", role="Graduate Policy Analyst", allow_draft=False)
    assert p_cv.exists()
    d = _D(str(p_cv))
    cv_text = "\n".join(p.text for p in d.paragraphs)
    assert "Alex Example" in cv_text
    assert "Example University" in cv_text
    assert "Drafted 3 policy briefs" in cv_text
    # 4. NO tables
    assert len(d.tables) == 0, "ATS: no tables"
    # 5. Heading order: EDUCATION and EXPERIENCE present
    assert "EDUCATION" in cv_text
    assert "EXPERIENCE" in cv_text
    # 6. Bullets present: there should be paragraphs styled List Bullet
    bullet_texts = [p.text for p in d.paragraphs if p.style and p.style.name == "List Bullet"]
    assert any("Drafted 3" in t for t in bullet_texts), bullet_texts
    # 7. Document property title set
    assert "Alex Example" in (d.core_properties.title or "")
    assert "Graduate Policy Analyst" in (d.core_properties.title or "")

    # 8. Cover letter export
    p_let = export_letter_docx(SAMPLE_LETTER, SAMPLE_PERSONAL, SAMPLE_JOB, out_dir / "letter.docx",
                               approved=True, allow_draft=False)
    assert p_let.exists()
    d2 = _D(str(p_let))
    let_text = "\n".join(p.text for p in d2.paragraphs)
    assert "Dear Hiring Manager" in let_text
    assert "Yours sincerely" in let_text
    assert "Alex Example" in let_text
    assert len(d2.tables) == 0

    # 9. Refusing un-approved without allow_draft
    try:
        export_cv_docx(SAMPLE_CV, out_dir / "bad.docx", approved=False, allow_draft=False)
        assert False, "should have raised"
    except RuntimeError as e:
        assert "un-approved" in str(e) or "approved" in str(e)

    # 10. Plain text exports
    tx = export_cv_text(SAMPLE_CV)
    assert "Alex Example" in tx
    tl = export_letter_text(SAMPLE_LETTER)
    assert "Dear Hiring Manager" in tl

    # 11. Margins set
    for pth in (p_cv, p_let):
        dd = _D(str(pth))
        for sec in dd.sections:
            assert abs(sec.top_margin - MARGIN) < 1  # within 1 cm

    print("SELFTEST PASSED")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.demo:
        run_demo()
    elif a.selftest:
        if Document is None:
            raise SystemExit("python-docx not installed. pip install python-docx")
        run_selftest()
    else:
        print("Use --demo or --selftest.")


if __name__ == "__main__":
    main()
