"""Sync (Playwright sync API) click and solver helpers for scripts that cannot be async.

Same names and behaviour as shields.clicker and shields.solver, but plain functions that take a
sync Playwright page. Stdlib only: does not import patchright.
"""
import json
import math
import os
import random
import time
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from contracts import DomainConfig, Exhausted

_FRAME_HOST = "challenges.cloudflare.com"
_CHECKBOX_OFFSET_PX = 21.0   # the checkbox is drawn about this far from the widget's left edge
_API = "https://api.capsolver.com"
_POLL_S = 3.0
_TIMEOUT_S = 120.0
_HTTP_TIMEOUT_S = 30

_INJECT_JS = """
(token) => {
  const input = document.querySelector('input[name="cf-turnstile-response"]');
  if (!input) return false;
  input.value = token;
  input.dispatchEvent(new Event('input', { bubbles: true }));
  input.dispatchEvent(new Event('change', { bubbles: true }));
  const widget = input.closest('[data-callback]') || document.querySelector('[data-callback]');
  const name = widget && widget.getAttribute('data-callback');
  if (name && typeof window[name] === 'function') window[name](token);
  return true;
}
"""


def _find_widget(page: Any) -> tuple[Any, dict[str, float]] | None:
    """Find the visible challenge frame and its bounding box, waiting up to ~8 s."""
    # The iframe can sit inside a closed shadow root, so CSS selectors cannot see it. It is
    # still listed in page.frames, and frame_element() reaches it through the browser itself.
    for _ in range(8):
        for frame in page.frames:
            if _FRAME_HOST in frame.url:
                try:
                    box = frame.frame_element().bounding_box()
                except Exception:
                    continue
                if box and box["width"] >= 100 and box["height"] >= 30:   # not the tiny hidden stage
                    return frame, box
        page.wait_for_timeout(1000)
    return None


def solve_turnstile_click(page: Any, cfg: DomainConfig) -> bool:
    """One humanised click on the Turnstile checkbox. True if a click was dispatched.

    Never raises. ``cfg`` is accepted for parity with shields.clicker and is not used.
    """
    try:
        found = _find_widget(page)
        if found is None:
            return False
        frame, box = found
        page.wait_for_timeout(1500)   # let the widget finish drawing
        box = frame.frame_element().bounding_box() or box
        # A widget at the bottom edge of the default tab can make the click land outside the page.
        viewport = page.viewport_size or {"width": 1280, "height": 720}
        if box["y"] + box["height"] > viewport["height"] - 40:
            page.set_viewport_size({"width": viewport["width"], "height": int(box["y"] + box["height"] + 150)})
            page.wait_for_timeout(1000)
            box = frame.frame_element().bounding_box() or box

        x = box["x"] + _CHECKBOX_OFFSET_PX + random.gauss(0, 1.5)
        y = box["y"] + box["height"] / 2 + random.gauss(0, 1.5)

        # Approach along a curved path from a random point 120-250 px away, eased at both ends.
        angle = random.uniform(0, 2 * math.pi)
        dist = random.uniform(120, 250)
        sx, sy = x + dist * math.cos(angle), y + dist * math.sin(angle)
        mx = (sx + x) / 2 + random.uniform(-30, 30)
        my = (sy + y) / 2 + random.uniform(-30, 30)
        for i in range(1, 26):
            t = i / 25
            e = 3 * t * t - 2 * t * t * t
            page.mouse.move((1 - e) ** 2 * sx + 2 * (1 - e) * e * mx + e * e * x,
                            (1 - e) ** 2 * sy + 2 * (1 - e) * e * my + e * e * y)
            page.wait_for_timeout(random.randint(8, 16))
        page.wait_for_timeout(int(random.lognormvariate(math.log(0.18), 0.4) * 1000))
        page.mouse.click(x, y)
        return True
    except Exception:
        return False


def _post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    """POST JSON to CapSolver and return the decoded reply."""
    req = urllib.request.Request(
        _API + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT_S) as resp:
        reply = json.loads(resp.read().decode("utf-8"))
    if not isinstance(reply, dict):
        raise ValueError("unexpected CapSolver reply")
    return reply


def _proxy_string(proxy: str) -> str:
    """Convert ``scheme://user:pass@host:port`` to CapSolver's ``scheme:host:port[:user:pass]``."""
    parts = urlsplit(proxy)
    out = f"{parts.scheme or 'http'}:{parts.hostname}:{parts.port}"
    if parts.username:
        out += f":{parts.username}:{parts.password or ''}"
    return out


def solve_turnstile(
    sitekey: str,
    page_url: str,
    proxy: str | None = None,
    api_key_env: str = "CAPSOLVER_KEY",
) -> str:
    """Solve a Turnstile widget via CapSolver and return the token.

    Raises RuntimeError if the API key env var is unset, Exhausted on error or timeout.
    """
    api_key = os.environ.get(api_key_env)
    if not api_key:
        raise RuntimeError(f"environment variable {api_key_env} is not set")

    task: dict[str, Any] = {
        "type": "AntiTurnstileTaskProxyLess",
        "websiteURL": page_url,
        "websiteKey": sitekey,
    }
    if proxy:
        task["type"] = "AntiTurnstileTask"
        task["proxy"] = _proxy_string(proxy)

    try:
        created = _post("/createTask", {"clientKey": api_key, "task": task})
        if created.get("errorId"):
            raise Exhausted(f"createTask failed: {created.get('errorDescription')}")
        task_id = created["taskId"]
        deadline = time.monotonic() + _TIMEOUT_S
        while time.monotonic() < deadline:
            time.sleep(_POLL_S)
            result = _post("/getTaskResult", {"clientKey": api_key, "taskId": task_id})
            if result.get("errorId"):
                raise Exhausted(f"getTaskResult failed: {result.get('errorDescription')}")
            if result.get("status") == "ready":
                return str(result["solution"]["token"])
    except (OSError, ValueError, KeyError) as exc:
        raise Exhausted(f"solver error: {exc}") from exc
    raise Exhausted(f"no solution within {_TIMEOUT_S:.0f}s")


def inject_token(page: Any, token: str) -> None:
    """Fill the hidden cf-turnstile-response input and fire the widget callback.

    Does nothing if the input is absent.
    """
    page.evaluate(_INJECT_JS, token)
