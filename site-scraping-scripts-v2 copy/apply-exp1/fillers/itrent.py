"""iTrent (*.webitrent.com: councils, NI public bodies). 'Apply' -> sign in / register -> sections -> 'Submit' (never pressed)."""
from . import _generic

NAME, ACCOUNT = "iTrent", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now| online| for this (job|vacancy))?)$")
