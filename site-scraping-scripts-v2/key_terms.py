"""Settings for the term lists in browse.py.  Edit here; restart the dashboard (or press R in it) after changes.

LEVEL_TERMS / FIELD_TERMS = the fixed right-hand lists: (label shown, regex on the lower-case job title). A job counts once per term.
FOLD / PREFIX_FOLD = variants the auto-learned left-hand list counts as ONE term (grad / graduates -> graduate).
STOP = filler words never shown on the left.  Place names are removed automatically (words common in the location column).
Words are matched as WHOLE words, so "internal" and "international" never count as internship."""

# Level / type terms: what KIND of job (the same in every industry).  Usually what you INCLUDE.
LEVEL_TERMS = [
    ("graduate", r"\b(grad|grads|graduate|graduates|graduation)\b"),
    ("internship", r"\b(intern|interns|internship|internships)\b"),
    ("placement", r"\bplacements?\b"),
    ("trainee", r"\btrainees?\b"),
    ("apprentice", r"\bapprentic\w*"),
    ("scheme", r"\bschemes?\b"),
    ("programme", r"\bprogramm?es?\b|\bprograms?\b"),
    ("entry level", r"\bentry[- ]level\b"),
    ("junior", r"\b(junior|jr)\b"),
    ("assistant", r"\bassistants?\b"),
    ("analyst", r"\banalysts?\b"),
]

# Field / industry terms: what the job is ABOUT.  Usually what you EXCLUDE, or KEEP ANYWAY (rescue from an exclusion).
# Starting list, edit freely.  engineer and engineering are separate on purpose (not grouped yet).
FIELD_TERMS = [
    ("finance", r"\bfinanc\w*"),
    ("investment", r"\binvestments?\b"),
    ("banking", r"\bbank\w*"),
    ("accounting", r"\b(accountants?|accountancy|accounting|audit\w*|tax|taxation)\b"),
    ("policy", r"\b(policy|policies)\b"),
    ("politics", r"\b(politic\w*|parliament\w*|mp)\b"),
    ("public sector", r"\bpublic sector\b"),
    ("research", r"\bresearch\w*"),
    ("engineer", r"\bengineers?\b"),
    ("engineering", r"\bengineering\b"),
    ("software", r"\bsoftware\b"),
    ("data", r"\bdata\b"),
    ("legal", r"\b(legal|law|lawyers?|solicitors?|paralegals?)\b"),
    ("marketing", r"\bmarketing\b"),
    ("sales", r"\bsales\b"),
    ("consulting", r"\b(consult\w*)\b"),
    ("healthcare", r"\b(nurse|nurses|nursing|clinical|healthcare|medical)\b"),
    ("teaching", r"\b(teacher|teachers|teaching)\b"),
    ("construction", r"\b(construction|surveyor|surveying)\b"),
]
KEY_TERMS = LEVEL_TERMS + FIELD_TERMS  # the right-hand lists show LEVEL_TERMS and FIELD_TERMS separately

# whole-word variants folded into one term on the left-hand list
FOLD = {
    "grad": "graduate", "grads": "graduate", "graduates": "graduate", "graduation": "graduate",
    "intern": "internship", "interns": "internship", "internships": "internship",
}
# any word starting with ... folded into one term
PREFIX_FOLD = [("financ", "finance"), ("apprentic", "apprentice")]

STOP = set("""
the and for with from into onto over under per via not all any our your you are was were has have had will can may
a an at as by in of on or to up us we is it be this that these those their its
ltd limited plc llp llc inc corp co uk gb eu
de la le les des du et en un une pour sur au aux da di del und der die das fur mit zu von
""".split())
ALLOW_SHORT = {"it", "hr", "pr", "ai", "qa", "ux", "ui", "bi", "pa", "ea"}
