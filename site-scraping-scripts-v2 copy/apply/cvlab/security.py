"""Host and Origin checks for local servers. A web page on another site must not be able to read or change personal data
here (DNS rebinding sends a foreign Host; a form on another site sends a foreign Origin)."""
import urllib.parse

LOCAL = {"127.0.0.1", "localhost", "::1", "[::1]"}
SAFE = {"GET", "HEAD", "OPTIONS"}


def _host_of(value):
    v = (value or "").strip()
    if not v:
        return ""
    if "//" not in v:
        v = "//" + v
    try:
        return (urllib.parse.urlparse(v).hostname or "").lower()
    except ValueError:
        return ""


def host_ok(headers):
    """The Host header must name this computer. A missing Host is refused."""
    return _host_of(headers.get("Host")) in LOCAL


def origin_ok(method, headers):
    """Reading pages needs only a good Host. Changing anything needs a local Origin or Referer (a missing one is refused)."""
    if headers.get("Sec-Fetch-Site", "").lower() == "cross-site":
        return False
    if method.upper() in SAFE:
        return True
    o = headers.get("Origin") or headers.get("Referer")
    if not o:
        return headers.get("Sec-Fetch-Site", "").lower() == "same-origin"
    return _host_of(o) in LOCAL


def check(method, headers):
    """None if fine, else a short reason."""
    if not host_ok(headers):
        return "Forbidden: this server only answers requests addressed to this computer."
    if not origin_ok(method, headers):
        return "Forbidden: untrusted Origin."
    return None


def install(handler_cls):
    """Check Host and Origin on EVERY request this server class receives, before any route runs (at the point the request line and headers
    have been read). Safe to call twice."""
    if getattr(handler_cls, "_cvlab_guarded", False):
        return handler_cls
    orig = handler_cls.parse_request

    def guarded(self):
        if not orig(self):
            return False
        why = check(self.command or "GET", self.headers)
        if why:
            self.send_error(403, why)
            return False
        return True
    handler_cls.parse_request = guarded
    handler_cls._cvlab_guarded = True
    return handler_cls
