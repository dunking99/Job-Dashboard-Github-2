"""Eightfold career sites (careers.britishcouncil.org, *.eightfold.ai). 'Apply' -> a one-page form with CV upload
(some ask you to sign in) -> 'Submit' (never pressed)."""
from . import _generic

NAME, ACCOUNT = "Eightfold", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now)?|apply for (this )?(job|position)|i'?m interested)$")
