"""EPSO / EU Careers (eu-careers.europa.eu, EU institutions). Needs an EU Login account and an EPSO profile; the
application is filled in your EPSO account pages; 'Validate and submit' is never pressed."""
from . import _generic

NAME, ACCOUNT = "EPSO", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now| online)?|start (your )?application|apply via epso)$")
