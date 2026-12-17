"""Lumesse TalentLink (*.lumessetalentlink.com, careers sites with /apply?jobId=): candidate account, sections.
Never submits. Written from how the system is known to work (no real form was filled): never tried."""
from . import _generic

NAME, ACCOUNT = "TalentLink", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now| online| here| for this (job|role|position|vacancy))?|start (your )?application|i'?m interested)$")
