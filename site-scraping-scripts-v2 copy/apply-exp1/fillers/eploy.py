"""Eploy (*.eploy.net: Alan Turing Institute and other public bodies). 'Apply' -> sign in or register -> form pages
-> 'Submit' (never pressed)."""
from . import _generic

NAME, ACCOUNT = "Eploy", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now| online| for this (job|role|vacancy))?)$")
