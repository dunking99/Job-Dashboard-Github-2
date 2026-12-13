"""Trac (apps.trac.jobs, NHS trusts and some councils). Sign in / register, then sections with 'Save and continue'
and a final 'Submit' (never pressed)."""
from . import _generic

NAME, ACCOUNT = "Trac", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( online| now| for this job)?|start application)$")
