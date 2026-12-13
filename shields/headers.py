"""Produce realistic, internally consistent browser header sets."""
import random
import re

# ASSUMPTION: Chrome majors 145-147 stand in for "3 recent builds"; refresh them periodically.
_COMBOS: list[tuple[str, str]] = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
        "Windows",
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
        "macOS",
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
        "Linux",
    ),
]

_CHROME_RE = re.compile(r"Chrome/(\d+)\.")


def _build(ua: str, platform: str) -> dict[str, str]:
    match = _CHROME_RE.search(ua)
    assert match is not None, ua
    major = match.group(1)
    return {
        "User-Agent": ua,
        "sec-ch-ua": (
            f'"Chromium";v="{major}", "Not-A.Brand";v="24", "Google Chrome";v="{major}"'
        ),
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": f'"{platform}"',
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "image/avif,image/webp,image/apng,*/*;q=0.8"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "sec-fetch-site": "none",
        "sec-fetch-mode": "navigate",
        "sec-fetch-dest": "document",
        "sec-fetch-user": "?1",
        "priority": "u=0, i",
    }


def profile() -> dict[str, str]:
    """Return a full header set from one randomly chosen (UA, platform) combo."""
    ua, platform = random.choice(_COMBOS)
    return _build(ua, platform)


def apply(resp_headers: dict[str, str]) -> dict[str, str]:
    """Return the full header set for the UA found in ``resp_headers``.

    Keeps the UA that earned a response's cookies paired with those cookies; if no
    known UA is present, falls back to a fresh ``profile()``.
    """
    # ASSUMPTION: the UA is read from a "User-Agent" key (any case) in ``resp_headers``,
    # since the Response contract carries no separate UA field.
    ua = next((v for k, v in resp_headers.items() if k.lower() == "user-agent"), None)
    for combo_ua, platform in _COMBOS:
        if combo_ua == ua:
            return _build(combo_ua, platform)
    return profile()
