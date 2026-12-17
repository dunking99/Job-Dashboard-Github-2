"""Civil Service Jobs (civilservicejobs.service.gov.uk). 'Apply now' -> sign in (email + password; new users register
once) -> application sections, each with 'Save and continue' -> final 'Submit application' (never pressed).
Written answers (behaviours / personal statement) come from your saved per-company answers."""
from . import _generic

NAME, ACCOUNT = "Civil Service Jobs", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now| for this job)?|start application|continue application)$")
