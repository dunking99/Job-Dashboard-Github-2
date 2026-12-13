"""iCIMS (*.icims.com, jobs.aon.com...). The job sits in a frame; 'Apply for this job online' -> email -> sign in or
create a profile -> several pages with 'Next' / 'Save & Continue' -> 'Submit' (never pressed)."""
from . import _generic

NAME, ACCOUNT = "iCIMS", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply for this job( online)?|apply now|apply)$")
