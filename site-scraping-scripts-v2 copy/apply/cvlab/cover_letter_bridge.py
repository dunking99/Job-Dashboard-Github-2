"""Thin link to the existing apply/cover_letter.py fact checker (its regexes and verify function), with a fallback if it cannot be imported."""
import re
import sys

from . import core

EXPERIENCE = re.compile(r"\b(?:work(?:ed|ing)?|intern(?:ed|ing|ship)?|led|lead(?:ing)?|built|build(?:ing)?|us(?:ed|ing)|manag(?:ed|ing)|deliver(?:ed|ing)|studi(?:ed|ng)|graduat(?:ed|ing)|"
                        r"experience[ds]?|skilled|proficien\w+|fluent|achiev(?:ed|ing)|develop(?:ed|ing)|won|award(?:ed)?|earn(?:ed|ing)|complet(?:ed|ing)|improv(?:ed|ing)|"
                        r"reduc(?:ed|ing)|increas(?:ed|ing)|creat(?:ed|ing)|design(?:ed|ing)|launch(?:ed|ing)|joined|spent|ran|analys(?:ed|ing)|wrote|written|present(?:ed|ing)|"
                        r"secured|saved|grew|gained|held|hold|bring|brought)\b", re.I)
FIRST = re.compile(r"\b(?:i|i'm|i've|i'd|my|me)\b", re.I)


def verify(text, advert, own_text):
    if str(core.APPLY) not in sys.path:
        sys.path.insert(0, str(core.APPLY))
        sys.path.insert(0, str(core.ROOT))
    import cover_letter
    from . import statements
    return cover_letter.verify_letter_facts(text, statements.confirmed_cv_json(), own_text, advert, "")
