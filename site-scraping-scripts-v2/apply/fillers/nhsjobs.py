"""NHS Jobs (www.jobs.nhs.uk). 'Apply for this job' -> sign in to your NHS Jobs account (email + password; new users
create one once) -> application sections with 'Save and continue' -> 'Submit application' (never pressed). Some adverts
send you to Trac or the trust's own site instead: the filler then carries on with whatever form is shown."""
from . import _generic

NAME, ACCOUNT = "NHS Jobs", True


def read(job):
    return _generic.browser_read(job)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply (for this job|now|online)|apply|start (your )?application)$")
