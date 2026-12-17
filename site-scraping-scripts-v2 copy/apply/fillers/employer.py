"""Links that are NOT an application system yet: job boards (Bright Network, eFinancialCareers, Reed, Gradcracker...) and
employer sites whose system was never identified. This module makes ONE move and then hands over:
  1. press the board's / employer's 'Apply' button (opens the real application, sometimes in a new tab; sends nothing);
  2. look at the address it landed on (apply.platform_of): if that is a system with its own filler, that filler takes over
     (its start step, hooks, Next button, review check);
  3. otherwise the shared engine fills whatever plain form is showing, with the same rules (never Submit/Apply/Send).
Nothing here signs in, creates an account or presses a submit-like button."""
import re

import apply
from . import _generic, engine

NAME, ACCOUNT = "Employer link", True
APPLY_PAT = (r"^(apply( now| online| here| for this (job|role|position|vacancy|opportunity))?|apply on (the )?(company|employer)"
             r"('s)? (site|website)|apply externally|visit (the )?(company|employer) (site|website)|start (your )?application|"
             r"view (and )?apply)$")
_FORWARD = {"fill_hook", "before_page", "is_review", "find_next", "account"}
_target = None


def __getattr__(name):                         # PEP 562: hooks of the module we handed over to
    if _target is not None and name in _FORWARD and hasattr(_target, name):
        return getattr(_target, name)
    raise AttributeError(name)


def read(job):
    return _generic.browser_read(job)


def handed_over_to():
    return getattr(_target, "NAME", None)


def start(page, ctx):
    global _target
    import fillers
    _target = None
    _generic.start_apply(page, ctx, APPLY_PAT)
    page = ctx.get("page", page)
    plat = apply.platform_of(page.url)
    mod = fillers.get(plat) if plat else None
    if mod is not None and mod is not fillers.get("Employer link") and hasattr(mod, "NAME"):
        _target = mod
        ctx["platform"], ctx["tenant"] = mod.NAME, engine.tenant_of(page.url)
        print(f"  the link led to {mod.NAME}: handing over to its filler")
        if hasattr(mod, "start"):
            mod.start(page, ctx)
    else:
        print("  the link led to a form on the employer's own site (system not recognised): using the plain-form filler")
