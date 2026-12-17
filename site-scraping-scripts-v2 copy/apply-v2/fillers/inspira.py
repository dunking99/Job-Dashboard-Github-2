"""UN careers (careers.un.org / Inspira). Needs a UN careers account; the 'Personal History Profile' pages are
filled from applicant.json and saved answers; final 'Submit' never pressed."""
from . import _generic

NAME, ACCOUNT = "UN Inspira", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now)?|apply for this job)$")
