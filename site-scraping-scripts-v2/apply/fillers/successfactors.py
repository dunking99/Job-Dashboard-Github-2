"""SAP SuccessFactors (careerN.successfactors.com / sapsf.eu, and company career sites on it: HSBC, Mott MacDonald,
Allianz, Vodafone...). 'Apply now' -> sign in or create an account -> one long form -> 'Apply' (= submit, never pressed)."""
from . import _generic

NAME, ACCOUNT = "SuccessFactors", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^apply( now)?\W*$", wait=6000)
