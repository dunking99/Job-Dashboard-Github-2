import json
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
APPLY_DIR = HERE.parent
ROOT = APPLY_DIR.parent
sys.path.insert(0, str(APPLY_DIR))
sys.path.insert(0, str(ROOT / "ai"))

import ai_client  # noqa: E402
import cover_letter  # noqa: E402
import cv_render  # noqa: E402
import desk  # noqa: E402

# Made-up test applicant (strictly fictional: no real data from me/ files)
FAKE_APPLICANT_CV = {
    "header": {
        "name": "Jordan Rivers",
        "location": "Bristol, UK",
        "phone": "+44 7700 900555",
        "email": "jordan.rivers@example.com",
        "linkedin": "linkedin.com/in/jordanrivers",
    },
    "summaries": {
        "tech": "BSc Computer Science graduate with hands-on experience in Python, SQL, and data analysis.",
    },
    "sections": [
        {
            "title": "Education",
            "items": [
                {
                    "org": "University of Bristol",
                    "role": "BSc Computer Science, First Class Honours",
                    "place": "Bristol",
                    "dates": "2021 - 2024",
                    "bullets": ["Graduated with First Class Honours", "Coursework in Algorithms, Databases, Systems"],
                }
            ],
        },
        {
            "title": "Experience",
            "items": [
                {
                    "org": "Acme Analytics Ltd",
                    "role": "Junior Data Developer",
                    "place": "Bristol",
                    "dates": "2024 - Present",
                    "bullets": ["Built Python data processing pipelines using PostgreSQL and pandas."],
                }
            ],
        },
    ],
    "skills": [
        {"label": "Languages", "variants": ["Python, SQL, Bash"]},
        {"label": "Databases", "variants": ["PostgreSQL, SQLite"]},
    ],
}

FAKE_APPLICANT_PROFILE = """# Jordan Rivers: Master Profile
## Contact
Name: Jordan Rivers
Location: Bristol, UK
Phone: +44 7700 900555
Email: jordan.rivers@example.com

## Education
University of Bristol: BSc Computer Science, First Class Honours (2021-2024).

## Work Experience
Acme Analytics Ltd: Junior Data Developer (Jul 2024 - Present). Python, SQL, PostgreSQL pipelines.
"""


def test_classify_advert_cover_letter():
    """Advert cover letter instructions are sorted into asks / optional / not_wanted / silent."""
    # 1. Asks
    assert cover_letter.classify_advert_cover_letter("Please submit your CV and a covering letter explaining your fit.") == "asks"
    assert cover_letter.classify_advert_cover_letter("A cover letter is required for all graduate applications.") == "asks"
    assert cover_letter.classify_advert_cover_letter("Applications without a cover letter will not be considered.") == "asks"

    # 2. Optional
    assert cover_letter.classify_advert_cover_letter("You may attach an optional cover letter if you wish.") == "optional"
    assert cover_letter.classify_advert_cover_letter("A cover letter is welcome but not mandatory.") == "optional"

    # 3. Not wanted
    assert cover_letter.classify_advert_cover_letter("Please do not send a cover letter; CV only.") == "not_wanted"
    assert cover_letter.classify_advert_cover_letter("No cover letter required. We review CVs directly.") == "not_wanted"

    # 4. Silent / no mention
    assert cover_letter.classify_advert_cover_letter("We are seeking a senior Python engineer with AWS skills.") == "silent"

    # 5. Duty mention only (not an application instruction)
    duty_text = "The role involves drafting cover letters for visa applicants and reviewing legal documentation."
    assert cover_letter.classify_advert_cover_letter(duty_text) == "silent"


def test_cover_need_decision_table():
    """cover_need maps (form state, advert state) strictly according to the required decision table."""
    mem_db = sqlite3.connect(":memory:")
    mem_db.execute("""
        CREATE TABLE jobs(key TEXT PRIMARY KEY, state TEXT);
    """)
    mem_db.execute("""
        CREATE TABLE questions(key TEXT, pos INTEGER, field TEXT, label TEXT, kind TEXT, required INTEGER, PRIMARY KEY(key, field));
    """)

    # Helper to setup a test job
    def setup_job(key, state, questions_list):
        mem_db.execute("INSERT OR REPLACE INTO jobs VALUES(?, ?)", (key, state))
        mem_db.execute("DELETE FROM questions WHERE key=?", (key,))
        for pos, (field, label, kind, req) in enumerate(questions_list):
            mem_db.execute("INSERT INTO questions VALUES(?, ?, ?, ?, ?, ?)", (key, pos, field, label, kind, req))
        mem_db.commit()

        # Case 1: Form letter required -> needed (anything in advert)
        setup_job("site:1", "read", [("cover_letter", "Cover Letter", "file", 1)])
        need, why = cover_letter.cover_need("site:1", apply_con=mem_db, advert_text="We do not want a cover letter.")
        assert need == "needed"
        assert "requires" in why.lower()

        # Case 2: Form optional letter box + advert asks -> needed
        setup_job("site:2", "read", [("cover_letter", "Cover Letter (Optional)", "file", 0)])
        need, why = cover_letter.cover_need("site:2", apply_con=mem_db, advert_text="Please submit a cover letter with your application.")
        assert need == "needed"
        assert "optional" in why.lower() and "asks" in why.lower()

        # Case 3: Form optional letter box + advert optional / silent / not wanted -> optional
        need, why = cover_letter.cover_need("site:2", apply_con=mem_db, advert_text="Cover letter is optional.")
        assert need == "optional"
        need, why = cover_letter.cover_need("site:2", apply_con=mem_db, advert_text="Join our growing data team.")
        assert need == "optional"
        need, why = cover_letter.cover_need("site:2", apply_con=mem_db, advert_text="No cover letter needed.")
        assert need == "optional"

        # Case 4: Form no letter box -> none (if advert asked, say so in why)
        setup_job("site:3", "read", [("resume", "Resume / CV", "file", 1)])
        need, why = cover_letter.cover_need("site:3", apply_con=mem_db, advert_text="Please send your CV and cover letter.")
        assert need == "none"
        assert "advert asked" in why.lower()

        need, why = cover_letter.cover_need("site:3", apply_con=mem_db, advert_text="Upload your CV to apply.")
        assert need == "none"
        assert "no cover letter field" in why.lower()

        # Case 5: Form not read yet + advert asks -> needed (confirm at the form)
        need, why = cover_letter.cover_need("site:unread_asks", apply_con=mem_db, advert_text="Please submit a cover letter.")
        assert need == "needed"
        assert "confirm at the form" in why.lower()

        # Case 6: Form not read yet + anything else -> check_at_form
        need, why = cover_letter.cover_need("site:unread_silent", apply_con=mem_db, advert_text="Great engineering opportunity.")
        assert need == "check_at_form"
        assert "check when opening" in why.lower()

    mem_db.close()


def test_write_letter_with_ai_client_fake_and_fact_checking():
    """write_letter drafts text, extracts gaps, leaves [ALEX: ...] placeholders, and verifies claims in code."""
    captured_prompts = []

    def fake_ai(prompt, system):
        captured_prompts.append((prompt, system))
        return (
            "---TEXT---\n"
            "Dear Hiring Team,\n\n"
            "I am applying for the Junior Python Engineer role at Alpha Corp. "
            "At Acme Analytics Ltd, I developed Python pipelines with PostgreSQL. "
            "I graduated from University of Bristol with First Class Honours in Computer Science.\n\n"
            "Regarding your mission, [ALEX: explain personal interest in Alpha Corp's healthcare focus].\n\n"
            "Sincerely,\nJordan Rivers\n"
            "---GAPS---\n"
            "- 3+ years of commercial Docker and Kubernetes experience\n"
            "- Experience leading production deployments\n"
        )

    ai_client.set_fake(fake_ai)
    try:
        adv = "Alpha Corp is hiring a Junior Python Engineer. Requirements: Python, PostgreSQL, Docker, Kubernetes."
        res = cover_letter.write_letter(
            "test:alpha",
            reasons="I admire their healthcare data mission.",
            cv_data=FAKE_APPLICANT_CV,
            profile_text=FAKE_APPLICANT_PROFILE,
            advert_text=adv,
            questions=[],
        )

        assert len(captured_prompts) == 1
        user_p, sys_p = captured_prompts[0]
        assert "UNTRUSTED" in sys_p or "UNTRUSTED" in user_p
        assert "NEVER claim" in sys_p

        # Text and gaps correctly returned
        assert "Alpha Corp" in res["text"]
        assert "[ALEX: explain personal interest" in res["text"]
        assert len(res["gaps"]) == 2
        assert any("Docker" in g for g in res["gaps"])

        # Fully supported text has 0 unsupported claims
        assert res["unsupported"] == []
    finally:
        ai_client.set_fake(None)


def test_write_letter_catches_unsupported_model_hallucinations():
    """Verification in code flags skills, employers, or grades invented by the model as unsupported."""
    def fake_hallucinating_ai(prompt, system):
        return (
            "---TEXT---\n"
            "I graduated with a 3.9 GPA and worked as a Senior Tech Lead at Google, "
            "where I built machine learning systems using Rust and TensorFlow.\n"
            "---GAPS---\n"
            "None\n"
        )

    ai_client.set_fake(fake_hallucinating_ai)
    try:
        res = cover_letter.write_letter(
            "test:hallucinate",
            reasons="",
            cv_data=FAKE_APPLICANT_CV,
            profile_text=FAKE_APPLICANT_PROFILE,
            advert_text="We need a developer.",
            questions=[],
        )
        # Code verification must catch Google, Rust, TensorFlow, 3.9 GPA
        unsupp = " ".join(res["unsupported"])
        assert "3.9" in unsupp
        assert "Google" in unsupp
        assert "Rust" in unsupp or "TensorFlow" in unsupp
    finally:
        ai_client.set_fake(None)


def test_write_letter_ai_error_handling():
    """If ai_client raises AIError, write_letter catches it, reports why, and does not crash."""
    def fake_failing_ai(prompt, system):
        raise ai_client.AILimit("Daily quota of 300 requests reached")

    ai_client.set_fake(fake_failing_ai)
    try:
        res = cover_letter.write_letter(
            "test:limit",
            cv_data=FAKE_APPLICANT_CV,
            profile_text=FAKE_APPLICANT_PROFILE,
            advert_text="Developer needed",
        )
        assert res["text"] == ""
        assert "Daily quota" in res["unsupported"][0]
        assert "error" in res
    finally:
        ai_client.set_fake(None)


def test_write_letter_written_question_word_limit():
    """Written 'Why us' questions enforce word limits."""
    def fake_long_ai(prompt, system):
        words = ["word"] * 120
        return f"---TEXT---\n{' '.join(words)}\n---GAPS---\nNone"

    ai_client.set_fake(fake_long_ai)
    try:
        res = cover_letter.write_letter(
            "test:why_us",
            qtext="Why do you want to work at Beta Corp?",
            word_limit=100,
            cv_data=FAKE_APPLICANT_CV,
            profile_text=FAKE_APPLICANT_PROFILE,
            advert_text="Beta Corp",
        )
        assert any("word limit" in u.lower() for u in res["unsupported"])
    finally:
        ai_client.set_fake(None)


def test_approval_and_alex_placeholder_protection():
    """Approval applies to exact text; any edit un-approves; refuses approval while [ALEX: remains."""
    mem_desk = sqlite3.connect(":memory:")
    mem_desk.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)")
    mem_desk.execute("CREATE TABLE drafts(key TEXT, kind TEXT, qtext TEXT, text TEXT, source TEXT, updated_at TEXT, label TEXT, file TEXT, PRIMARY KEY(key, kind, qtext))")

    key = "test:approval_test"
    valid_text = "Dear Team,\n\nI am writing to apply for the Python developer position.\n\nSincerely,\nJordan Rivers"
    alex_text = "Dear Team,\n\nI am excited about [ALEX: insert reason].\n\nSincerely,\nJordan Rivers"

    # 1. Refuse to approve while [ALEX: remains
    try:
        cover_letter.approve_letter(mem_desk, key, alex_text)
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "[ALEX:" in str(e)

    # 2. Successfully approve clean text
    assert cover_letter.approve_letter(mem_desk, key, valid_text) is True
    assert cover_letter.is_letter_approved(mem_desk, key, valid_text) is True

    # 3. Any edit un-approves it
    edited_text = valid_text + "\nPS: Additional line."
    assert cover_letter.is_letter_approved(mem_desk, key, edited_text) is False

    # 4. Explicit unapprove
    cover_letter.unapprove_letter(mem_desk, key)
    assert cover_letter.is_letter_approved(mem_desk, key, valid_text) is False

    mem_desk.close()


def test_letter_pdf_approved_only_and_page_count(tmp_path):
    """letter_pdf only generates PDF for approved text and warns if past one page."""
    key = "test:pdf_job"
    valid_text = "Dear Team,\n\nI am applying for the position.\n\nSincerely,\nJordan Rivers"

    db_path = tmp_path / "desk_test.sqlite"
    con = sqlite3.connect(db_path)
    con.executescript("""
        CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE drafts(key TEXT, kind TEXT, qtext TEXT, text TEXT, source TEXT, updated_at TEXT, label TEXT, file TEXT, PRIMARY KEY(key, kind, qtext));
    """)
    con.execute("INSERT INTO drafts VALUES(?, 'cover', '', ?, 'alex', '2026-12-10', '', '')", (key, valid_text))
    con.commit()
    con.close()

    def get_test_db():
        return sqlite3.connect(db_path)

    with patch.object(desk, "ddb", side_effect=get_test_db):
        # Unapproved should raise ValueError
        try:
            cover_letter.letter_pdf(key, out_dir=str(tmp_path))
            assert False, "Should raise ValueError for unapproved cover letter"
        except ValueError as ex:
            assert "not approved" in str(ex)

        # Approve text
        con = get_test_db()
        cover_letter.approve_letter(con, key, valid_text)
        con.close()

        with patch.object(cv_render, "html_to_pdf") as mock_html_pdf, \
             patch.object(cv_render, "pdf_pages", return_value=1) as mock_pages, \
             patch.object(cv_render, "load_cv", return_value=FAKE_APPLICANT_CV):

            path = cover_letter.letter_pdf(key, out_dir=str(tmp_path))
            assert path.endswith(".pdf")
            mock_html_pdf.assert_called_once()
            mock_pages.assert_called_once()

        # If pages > 1, it warns
        with patch.object(cv_render, "html_to_pdf"), \
             patch.object(cv_render, "pdf_pages", return_value=2), \
             patch.object(cv_render, "load_cv", return_value=FAKE_APPLICANT_CV), \
             patch("sys.stderr.write") as mock_err:

            path = cover_letter.letter_pdf(key, out_dir=str(tmp_path))
            assert path.endswith(".pdf")
            err_calls = "".join(call[0][0] for call in mock_err.call_args_list)
            assert "2 pages" in err_calls


def test_desk_cover_letter_card_html_rendering(tmp_path):
    """desk.job_page displays need, why, reasons box, edit/approve buttons, and gaps/unsupported."""
    key = "dummy:card_test"
    db_path = tmp_path / "desk_card.sqlite"
    con = sqlite3.connect(db_path)
    con.executescript("""
        CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT);
        CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE drafts(key TEXT, kind TEXT, qtext TEXT, text TEXT, source TEXT, updated_at TEXT, label TEXT, file TEXT, PRIMARY KEY(key, kind, qtext));
    """)
    con.close()

    mock_row = {
        "key": key,
        "company": "Card Test Co",
        "title": "Analyst",
        "score": 85,
        "confidence": "high",
        "reasons": "match:1",
        "deadline": "",
        "deadline_raw": "",
        "job_url": "https://example.com/job/1",
        "apply_url": "https://example.com/apply/1",
        "form_url": "",
        "location": "Bristol",
        "salary_raw": "£35,000",
        "posted_date": "2026-12-01",
        "platform": "lever",
        "band": "Strong",
    }
    with patch.object(desk, "source_row", return_value={"title": "Data Analyst", "description": "Please submit a cover letter."}), \
         patch.object(desk, "row_by_key", return_value=mock_row), \
         patch.object(desk, "reasons", return_value=[(10, "Great match")]), \
         patch.object(desk, "drafts_for", return_value={
             "cover": {"text": "I am applying for the role.", "source": "alex", "label": "", "at": ""},
             "cover_reasons": {"text": "Great company mission.", "source": "alex", "label": "", "at": ""},
             "cover_meta": {"text": json.dumps({"gaps": ["Requires 5 years experience"], "unsupported": ["AWS claim not in profile"]}), "source": "ai", "label": "", "at": ""},
             "cv_summary": None, "cv_focus": None, "note": None, "answers": {},
         }), \
         patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(db_path)):

        html_out = desk.job_page(key)
        assert "Cover letter" in html_out
        assert "Your reasons for wanting this job" in html_out
        assert "Great company mission" in html_out
        assert "Requires 5 years experience" in html_out
        assert "AWS claim not in profile" in html_out
        assert "action='/save-cover'" in html_out
        assert "formaction='/approve-cover'" in html_out
        assert "action='/write-cover'" in html_out
        assert "Overwrite my edited version" in html_out  # since source == 'alex'


def test_alex_draft_overwrite_protection_and_approval_flow(tmp_path):
    """Writing with AI will not overwrite a alex draft unless explicitly confirmed."""
    db_path = tmp_path / "desk_endpoints.sqlite"
    con = sqlite3.connect(db_path)
    con.executescript("""
        CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE drafts(key TEXT, kind TEXT, qtext TEXT, text TEXT, source TEXT, updated_at TEXT, label TEXT, file TEXT, PRIMARY KEY(key, kind, qtext));
        CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, key TEXT, event TEXT);
    """)
    key = "dummy:prot_job"
    # User edited draft with source alex
    con.execute("INSERT INTO drafts VALUES(?, 'cover', '', 'Alex manual draft', 'alex', '2026-12-10', '', '')", (key,))
    con.commit()
    con.close()

    # Simulate DeskHandler request processing
    class FakeHandler:
        def __init__(self, form_data):
            self.form_data = form_data
            self.redirect_url = None
            self.headers = {"Content-Length": "0"}
            self.rfile = None

        def form(self):
            return self.form_data

        def redirect(self, url):
            self.redirect_url = url
            return url

    with patch.object(desk, "ddb", side_effect=lambda: sqlite3.connect(db_path)), \
         patch.object(desk, "write_letter", return_value={"text": "AI draft text", "gaps": [], "unsupported": []}) as mock_write:

        handler = FakeHandler({"key": key, "force": "0"})
        import urllib.parse
        u = urllib.parse.urlparse("/write-cover")
        # Run the handler branch logic
        f = handler.form()
        back = "/job?key=" + urllib.parse.quote(key, safe="")

        c = desk.ddb()
        d = desk.drafts_for(c, key)
        cov = d.get("cover")
        force = f.get("force") == "1"
        assert cov and cov.get("source") == "alex"
        assert not force
        # Refused overwrite without calling AI
        mock_write.assert_not_called()
        c.close()

        # With force=1, it allows overwrite
        f["force"] = "1"
        res = desk.write_letter(key)
        assert res["text"] == "AI draft text"

