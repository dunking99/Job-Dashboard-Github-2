"""Small HTTP helpers for the public readers."""
import json
import urllib.error
import urllib.request

UA = {"User-Agent": "PersonalJobFinder/1.0", "Accept": "application/json"}


def get_json(url, data=None, headers=None, timeout=25):
    """Parsed JSON, or None on 404/410 (job taken down). Other errors raise."""
    h = dict(UA, **(headers or {}))
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return None
        raise


def get_text(url, timeout=25):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]}), timeout=timeout) as r:
            return r.read().decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return None, url
        raise


def q(pos, field, label, kind, req, opts=(), wl=None):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import apply
    return (pos, field, (label or "").strip(), kind, int(bool(req)), json.dumps(list(opts)), wl if wl else apply.word_limit(label))
