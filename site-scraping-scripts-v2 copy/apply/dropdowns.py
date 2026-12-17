"""Pick the dropdown option that means the same as an About me answer.

Forms word the same thing differently ("Man" / "Male", "I don't wish to answer" /
"Prefer not to say"). The wordings below come from the collected forms in wordings/.
Rule: fill only when exactly one option means the answer; otherwise leave it blank.
"""
import re


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


# (meaning, pattern on the lower-case, punctuation-free wording). First hit wins.
MEANINGS = [(m, re.compile(p)) for m, p in [
    ("decline", r"^decline\b|^(i )?(would )?(prefer|rather|choose) not\b|\b(do not|don t) (wish|want) to (answer|say|disclose|self identify|identify|specify)\b"),
    ("male", r"^(male|man)( including trans\w*( man| male)?)?$"),
    ("female", r"^(female|woman)( including trans\w*( woman| female)?)?$"),
    ("nonbinary", r"^non ?binary$"),
    ("he", r"^he him( his)?$"),
    ("she", r"^she her( hers)?$"),
    ("they", r"^they them( theirs?)?$"),
    ("straight", r"^(heterosexual|straight)( (or )?(heterosexual|straight))?$"),
    ("gay", r"^(gay( man)?|gay or lesbian|lesbian or gay|gay lesbian)$"),
    ("lesbian", r"^(lesbian|lesbian gay woman|gay woman)$"),
    ("bisexual", r"^(bisexual|bi)( and or pansexual)?$"),
    # ethnicity: a broad heading that lists its own "any other ..." is the whole group
    ("white", r"^white( caucasian| european| not hispanic or latin\w*)?$|^white\b.*\bany other white\b"),
    ("black", r"^black( british| or african american| african or caribbean)?$|^black\b.*\bany other black\b"),
    ("asian", r"^asian( american| or asian american| or asian british| british)?$|^asian\b.*\bany other asian\b"),
    ("mixed", r"^(mixed|two or more)\b"),
    ("white_british", r"^(white )?((english|welsh|scottish|northern irish)( (english|welsh|scottish|northern irish|or|british))*|british)$|^white uk$"),
    ("white_irish", r"^white irish$"),
    ("indian", r"^(asian (or asian british |british )?)?indian$"),
    ("pakistani", r"^(asian (or asian british |british )?)?pakistani$"),
    ("bangladeshi", r"^(asian (or asian british |british )?)?bangladeshi$"),
    ("chinese", r"^(asian (or asian british |british )?)?chinese$"),
    ("african", r"^(black (british |or black british )?)?african$"),
    ("caribbean", r"^(black (british |or black british )?)?caribbean$"),
    ("uk", r"^(the )?(united kingdom( of great britain and northern ireland)?|uk|great britain)$"),
    ("bachelor", r"^(bachelor|undergraduate degree|ba|bsc|llb)\b"),
    ("master", r"^(master|msc|ma|mphil)\b"),
    ("phd", r"^(phd|doctorate|doctoral)\b"),
    ("yes", r"^(yes|true|i agree)$"),
    ("no", r"^(no|false)$"),
]]

# If the form has no option as exact as the answer, the broader one is still true.
BROADER = {"white_british": "white", "white_irish": "white", "indian": "asian", "pakistani": "asian",
           "bangladeshi": "asian", "chinese": "asian", "african": "black", "caribbean": "black"}

# "Yes, I have a disability..." / "No, I do not..." sentences, on disability options only:
# elsewhere the words after "No" can say the opposite ("No, I currently require sponsorship").
_YES_NO = re.compile(r"^\s*(yes|no)\s*(?:[,.;:(\-–—]|\bi\b)(?!.*\bbut\b).*\bdisab", re.I)


def meaning(text):
    n = _norm(text)
    for name, pattern in MEANINGS:
        if pattern.search(n):
            return name
    m = _YES_NO.match(text or "")
    if m:
        return m.group(1).lower()
    return None


def same_meaning(answer, options):
    """The one option that means `answer`, or None."""
    wanted = meaning(answer)
    while wanted:
        hits = [o for o in options if meaning(o) == wanted]
        if hits:
            return hits[0] if len(hits) == 1 else None
        wanted = BROADER.get(wanted)
    return None
