"""JobTrain (apply.jobs.scot.nhs.uk = NHS Scotland, and *.jobtrain.co.uk public bodies). 'Apply' -> internal /
external choice -> sign in or register -> form sections with 'Save and continue' / 'Next' -> 'Submit' (never pressed)."""
from . import _generic

NAME, ACCOUNT = "JobTrain", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now| online| for this (job|post|vacancy))?|start (your )?application)$")
