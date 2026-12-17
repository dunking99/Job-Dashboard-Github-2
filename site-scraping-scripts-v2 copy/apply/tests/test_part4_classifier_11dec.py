"""Item 10 (11 Dec): the cover letter classifier must not stay silent on real asks.
All adverts here are made up."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import cover_letter as cl  # noqa: E402

CASES = [
    # (advert text, expected)
    ("Please apply with a cover letter, CV and work samples.", "asks"),
    ("Requirements:\n- CV\n- Cover letter\n- Transcripts", "asks"),
    ("To apply, send your CV together with a covering letter.", "asks"),
    ("Please reply with your CV and a cover letter.", "asks"),
    ("If you are interested, apply with your CV and a short cover letter.", "asks"),
    ("Applications should be sent by covering letter together with a copy of your CV.", "asks"),
    ("In your cover letter, please explain why you want this role.", "asks"),
    ("Within your cover letter, tell us about one book you admire.", "asks"),
    ("Please confirm your salary expectations in your cover letter.", "asks"),
    ("Your cover letter should address the person specification.", "asks"),
    ("A cover letter (max 2 pages) outlining your suitability.", "asks"),
    ("We would encourage you to include a cover letter.", "optional"),
    ("We'd also love a short cover letter.", "optional"),
    ("A cover letter may be submitted at your discretion.", "optional"),
    ("You do not need to submit a cover letter.", "not_wanted"),
    ("We don't need a lengthy cover letter.", "not_wanted"),
    ("Skip the cover letter, just send your CV.", "not_wanted"),
    ("Don't worry about a full cover letter.", "not_wanted"),
    ("No separate cover letter is required.", "not_wanted"),
    # job duties and commentary must stay silent
    ("Prepare market submissions, quote comparisons, cover letters and proposals for clients.", "silent"),
    ("Review, edit, and provide guidance on the creation of cover letters.", "silent"),
    ("Skip writing lengthy cover letters and tell us about your passion.", "silent"),
    ("CVs and cover letters are not visible to the panel until after shortlisting.", "silent"),
    ("We do not allow AI-generated content in your application (CV, cover letter).", "silent"),
    ("We create tools that help people build stronger resumes, cover letters and CVs.", "silent"),
]


def test_classifier_cases():
    bad = [(t, want, cl.classify_advert_cover_letter(t)) for t, want in CASES
           if cl.classify_advert_cover_letter(t) != want]
    assert not bad, "\n".join(f"{t!r}: wanted {w}, got {g}" for t, w, g in bad)


def test_no_text_is_silent():
    assert cl.classify_advert_cover_letter("") == "silent"
