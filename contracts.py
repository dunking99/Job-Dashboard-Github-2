"""Frozen type contract shared by every module of the scraper."""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class Challenge(Enum):
    """Kind of obstacle detected in a response."""

    NONE = "none"
    JS = "js"
    MANAGED = "managed"
    TURNSTILE = "turnstile"
    BLOCK = "block"
    RATELIMIT = "ratelimit"


class Tier(Enum):
    """Fetch strategy; values match the lowercase strings used in YAML."""

    HTTP = "http"
    BROWSER = "browser"
    CLICK = "click"
    SOLVER = "solver"


@dataclass
class Response:
    """Result of one fetch attempt. Only ``body`` is bytes."""

    status: int
    headers: dict[str, str]
    body: bytes
    cookies: dict[str, str]
    url: str


@dataclass
class DomainConfig:
    """Per-domain resilience settings; fields mirror the YAML domain blocks."""

    name: str
    tiers: list[Tier]
    proxies: list[str]
    max_attempts: int
    delay_ms: int
    sticky_proxy: bool
    selectors: dict[str, str]


@dataclass
class CookieRecord:
    """Stored session: cookies plus the UA and proxy that earned them."""

    domain: str
    cookies: dict[str, str]
    ua: str
    proxy: str | None
    expires_at: float


class Fetcher(Protocol):
    """A fetch strategy for one tier."""

    def fetch(
        self,
        url: str,
        cfg: DomainConfig,
        proxy: str | None = None,
        cookies: dict | None = None,
    ) -> Response:
        """Fetch ``url`` under ``cfg``, optionally via ``proxy`` with ``cookies``."""
        ...


class SessionStore(Protocol):
    """Persistent store of CookieRecords keyed by domain."""

    def get(self, domain: str) -> CookieRecord | None:
        """Return the stored record for ``domain``, or None."""
        ...

    def put(self, rec: CookieRecord) -> None:
        """Store ``rec``, replacing any record for the same domain."""
        ...


class ProxyPool(Protocol):
    """Proxy source with health tracking."""

    def next(self, domain: str, sticky: bool) -> str:
        """Return a proxy for ``domain``; reuse the bound one when ``sticky``."""
        ...

    def mark_bad(self, proxy: str) -> None:
        """Flag ``proxy`` as failing so it is no longer returned."""
        ...


class Blocked(Exception):
    """A fetch was stopped by a challenge or block."""


class Exhausted(Exception):
    """All tiers and attempts were used without success."""
