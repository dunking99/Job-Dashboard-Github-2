"""
=====================================================================
PIECE 1.1  -  CHAPTER 1: FINDING
REQUIREMENT: Clean company / title / location text so that two copies of the same job look the same ("make equal jobs look equal").
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python normalise.py --demo     |     python normalise.py --selftest
Depends on: nothing (Python standard library only)
=====================================================================
"""

import re    # regular expressions: find and replace patterns in text
import html  # turns things like &nbsp; back into normal characters

UNKNOWN = "_unknown_"  # our convention: unknown text is the literal string _unknown_
MAX_LEN = 500          # never look at more than 500 characters of one string

# A short list of about 40 UK cities/regions. Used ONLY to spot a trailing
# "- London" at the end of a job title. Add more words here if you need to.
UK_PLACES = [
    "london", "manchester", "birmingham", "leeds", "glasgow", "edinburgh",
    "bristol", "liverpool", "sheffield", "cardiff", "belfast", "newcastle",
    "nottingham", "leicester", "southampton", "portsmouth", "reading",
    "luton", "milton keynes", "aberdeen", "dundee", "york", "bath",
    "oxford", "cambridge", "exeter", "brighton", "canterbury", "durham",
    "lancaster", "chester", "coventry", "plymouth", "st albans", "swansea",
    "derry", "lisburn", "england", "scotland", "wales", "northern ireland",
    "greater london",
]
UK_PLACES_SET = set(UK_PLACES)  # a set = fast "is this in the list?" checks


def _clean(text):
    """Shared first steps for every function: None becomes "", and we never
    work on more than MAX_LEN characters."""
    if text is None:
        return ""
    return str(text)[:MAX_LEN].strip()


def norm_company(text):
    """Standard form of a company name.
    "Barclays Bank PLC" -> "barclays bank"   (note: "bank" is KEPT on purpose,
    because it can be meaningful; only legal endings are removed)
    "_unknown_" -> ""
    """
    text = _clean(text)
    if text == "" or text == UNKNOWN:
        return ""
    text = text.lower()
    text = text.replace("&", " and ")
    # Remove punctuation but KEEP hyphens, so "Co-operative" stays one word.
    text = re.sub(r"[^\w\s-]", " ", text)
    # Legal endings we always drop, as whole words only.
    endings = {"ltd", "limited", "plc", "llp", "llc", "inc", "incorporated",
               "corp", "corporation", "co", "uk", "group", "holdings"}
    words = [w for w in text.split() if w not in endings]
    return " ".join(words)


def norm_title(text):
    """Standard form of a job title.
    - lowercase
    - remove bracketed noise: (m/f/d), (2027 intake), [Remote]
    - remove a trailing " - London" ONLY if the part after the dash is a
      known UK place from UK_PLACES
    - keep year words like 2027 when they are OUTSIDE brackets
    - collapse extra spaces
    "_unknown_" -> ""
    """
    text = _clean(text)
    if text == "" or text == UNKNOWN:
        return ""
    text = text.lower()
    text = re.sub(r"\([^)]*\)", " ", text)   # ( ... )
    text = re.sub(r"\[[^\]]*\]", " ", text)  # [ ... ]
    # trailing dash-location, only if it really is a UK place
    for dash in (" - ", " – ", " — "):
        if dash in text:
            head, _, tail = text.rpartition(dash)
            tail_words = re.sub(r"[^\w\s]", " ", tail.lower()).split()
            if tail_words and tail_words[0] in UK_PLACES_SET:
                text = head
            break
    text = re.sub(r"[^\w\s-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def split_locations(text):
    """Split a location string into separate places on ';' or '|'.
    We do NOT split on commas: "London, United Kingdom" is ONE place.
    "_unknown_" -> []
    """
    text = _clean(text)
    if text == "" or text == UNKNOWN:
        return []
    return [p.strip() for p in re.split(r"[;|]", text) if p.strip()]


def norm_place(text):
    """Standard form of one place: "London, United Kingdom" -> "london".
    Removes the words united kingdom / uk / england / greater / city of and
    punctuation. "_unknown_" -> "".
    """
    text = _clean(text)
    if text == "" or text == UNKNOWN:
        return ""
    text = text.lower()
    for phrase in ("united kingdom", "uk", "england", "greater", "city of"):
        text = re.sub(r"\b" + re.escape(phrase) + r"\b", " ", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def primary_place(text):
    """The FIRST place in a location string, normalised. "" if none."""
    places = split_locations(text)
    return norm_place(places[0]) if places else ""


def strip_html_noise(text):
    """Remove stray HTML tags and entities (&nbsp; etc.) from text, collapse
    whitespace. Some descriptions still carry these. "_unknown_" -> "".
    """
    text = _clean(text)
    if text == "" or text == UNKNOWN:
        return ""
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)  # drop script/style blocks
    text = re.sub(r"(?s)<[^>]+>", " ", text)                    # drop all other tags
    text = html.unescape(text)                                  # &nbsp; -> space, &amp; -> &
    text = text.replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def demo():
    """Show each function on a few example strings so you can see it work."""
    print("=== PIECE 1.1 DEMO (normalise.py) ===")
    for raw in ["Barclays Bank PLC", "BARCLAYS & CO", "Wise Payments Ltd",
                "The Co-operative Group", "_unknown_", None]:
        print(f"norm_company({raw!r}) = {norm_company(raw)!r}")
    for raw in ["Graduate Analyst (m/f/d) - London",
                "Graduate Analyst (2027 intake) - London",
                "Analyst 2027 - Edinburgh", "(m/f/d)", "_unknown_"]:
        print(f"norm_title({raw!r}) = {norm_title(raw)!r}")
    loc = "London, United Kingdom; New York, NY, United States"
    print(f"split_locations({loc!r}) = {split_locations(loc)!r}")
    print(f"norm_place('London, United Kingdom') = {norm_place('London, United Kingdom')!r}")
    print(f"norm_place('Zürich, Switzerland') = {norm_place('Zürich, Switzerland')!r}")
    print(f"primary_place({loc!r}) = {primary_place(loc)!r}")
    print(f"primary_place('_unknown_') = {primary_place('_unknown_')!r}")
    print(f"strip_html_noise('<p>Hello&nbsp;world</p>') = {strip_html_noise('<p>Hello&nbsp;world</p>')!r}")


def selftest():
    """Plain assert checks. Prints SELFTEST PASSED if all hold."""
    assert norm_company("Barclays Bank PLC") == "barclays bank"
    assert norm_company("Wise Payments Ltd") == "wise payments"
    assert norm_company("_unknown_") == ""
    assert norm_company(None) == ""
    assert norm_company("BARCLAYS & CO") == "barclays and"
    assert norm_company("The Co-operative Group") == "the co-operative"
    assert norm_title("Graduate Analyst (m/f/d) - London") == "graduate analyst"
    assert norm_title("Graduate Analyst (2027 intake) - London") == "graduate analyst"
    assert norm_title("Analyst 2027 - Edinburgh") == "analyst 2027"  # year outside brackets kept
    assert norm_title("(m/f/d)") == ""                                # title that is only a bracket
    assert norm_title("_unknown_") == ""
    assert norm_place("London, United Kingdom") == "london"
    assert split_locations("London, United Kingdom; New York, NY, United States") == \
        ["London, United Kingdom", "New York, NY, United States"]
    assert split_locations("_unknown_") == []
    assert primary_place("London, United Kingdom; New York, NY") == "london"
    assert primary_place("_unknown_") == ""
    assert norm_place("Zürich, Switzerland") == "zürich switzerland"  # unicode survives
    assert strip_html_noise("<p>Hello&nbsp;world</p>") == "Hello world"
    assert len(norm_title("x" * 600)) <= 500                           # long strings are cut off
    print("SELFTEST PASSED")


if __name__ == "__main__":
    import sys
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print("Run with:  python normalise.py --demo   or   python normalise.py --selftest")
