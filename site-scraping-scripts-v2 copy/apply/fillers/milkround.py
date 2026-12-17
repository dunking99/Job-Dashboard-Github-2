"""Milkround easy apply (milkround.com job pages whose Apply stays on Milkround). Needs your Milkround account and a
UK connection (a US VPN gets 'Access Denied'). 'Apply' -> sign in -> CV / cover letter / questions -> 'Send application'
(never pressed)."""
from . import _generic

NAME, ACCOUNT = "Milkround", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now)?|easy apply|quick apply)$")
