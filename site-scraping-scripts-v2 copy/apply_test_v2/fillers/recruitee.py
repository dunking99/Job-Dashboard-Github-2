"""Recruitee (<company>.recruitee.com/o/<slug>, also employer domains such as careers.x.com/o/<slug>). No account.
The form is <job link>/c/new: full name, email, phone, CV, cover letter, then the employer's own questions on ONE page.
Questions are read from the public JSON <host>/api/offers/<slug>. Never submits.
Written from a public job's JSON and page (nothing typed on a real site): never tried."""
import re

from . import _generic
from ._http import get_json, q

NAME, ACCOUNT = "Recruitee", False
ONE_PAGE = True
KINDS = {"string": "text", "text": "written", "single_choice": "choice", "multi_choice": "multichoice", "file": "file",
         "boolean": "choice", "date": "date", "number": "text"}


def _parts(url):
    m = re.match(r"(https://[^/]+)/o/([^/?#]+)", url or "")
    return (m.group(1), m.group(2)) if m else (None, None)


def form_url(url):
    host, slug = _parts(url)
    return f"{host}/o/{slug}/c/new" if host else url


def read(job):
    host, slug = _parts(job["url"])
    if not host:
        return _generic.browser_read(job)
    d = get_json(f"{host}/api/offers/{slug}")
    off = (d or {}).get("offer", d) if d else None
    if not off or off.get("status", "published") != "published":
        return {"state": "gone", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": []}
    out = []
    for i, oq in enumerate(off.get("open_questions") or []):
        if oq.get("kind") == "infobox":
            continue
        opts = [o.get("body", "") if isinstance(o, dict) else str(o) for o in (oq.get("options") or {}).get("items", [])] \
            if isinstance(oq.get("options"), dict) else []
        label = re.sub(r"<[^>]+>", " ", oq.get("body") or "").strip()
        out.append(q(i + 1, f"candidate.openQuestionAnswers.{oq.get('id')}", label, KINDS.get(oq.get("kind"), "text"),
                     oq.get("required"), opts))
    return {"state": "read", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": out}


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^apply( for this (job|position|role)| now)?$")
