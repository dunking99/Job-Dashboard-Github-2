"""Map a Response to a Challenge for the orchestrator."""
from contracts import Challenge, DomainConfig, Response

_BLOCK_MARKERS: tuple[str, ...] = ("cf-chl", "Just a moment", "Attention Required")
_TURNSTILE_MARKERS: tuple[str, ...] = ("challenges.cloudflare.com", "cf-turnstile")
_JS_MARKERS: tuple[str, ...] = ("cf-browser-verification", "_cf_chl_opt")


def _has_any(text: str, markers: tuple[str, ...]) -> bool:
    return any(m in text for m in markers)


def classify(resp: Response, cfg: DomainConfig) -> Challenge:
    """Return the Challenge for ``resp``; first matching rule wins."""
    text = resp.body.decode("utf-8", "ignore")

    if resp.status == 429:
        return Challenge.RATELIMIT
    if resp.status in (403, 503) and _has_any(text, _BLOCK_MARKERS):
        return Challenge.BLOCK
    if _has_any(text, _TURNSTILE_MARKERS):
        return Challenge.TURNSTILE
    if _has_any(text, _JS_MARKERS):
        return Challenge.JS
    if "cf_chl" in resp.url or "__cf_chl_tk" in resp.cookies:
        return Challenge.MANAGED
    marker = cfg.selectors["content_marker"]
    # ASSUMPTION: an empty content_marker never counts as present, so it falls through to BLOCK.
    if marker and marker in text:
        return Challenge.NONE
    return Challenge.BLOCK
