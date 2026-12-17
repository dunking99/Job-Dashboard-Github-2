"""Oleeo (*.tal.net: RSM, Morgan Stanley, Nomura, Rothschild, Fidelity, Barclays campus...). Account per employer
(some, like RSM, let you start before signing in). Each page's button is usually 'Submit' / 'Save': the filler fills the
page and WAITS for you to press it, then fills the next page. It never presses Submit itself."""
from . import _generic

NAME, ACCOUNT = "Oleeo", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now| online| for this (job|role|vacancy|opportunity))?|start (your )?application)$")
