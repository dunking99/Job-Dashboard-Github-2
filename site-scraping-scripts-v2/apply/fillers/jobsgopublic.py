"""Jobs Go Public (www.jobsgopublic.com). Jobs whose workflow is 'external' send you to the employer's site (the
filler carries on there with whatever form shows); the others use the Jobs Go Public form: sign in / register ->
sections -> 'Submit' (never pressed)."""
from . import _generic

NAME, ACCOUNT = "Jobs Go Public", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now| online| for this (job|role|vacancy))?|start (your )?application)$")
