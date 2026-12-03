"""Extensible job source adapter interfaces and compliant HTTP probe helpers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import ipaddress
import re
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.services.discovery.extractor import RawCollectedJob

SourceType = Literal[
    "job_website",
    "company_career_page",
    "telegram",
    "rss_feed",
    "other",
]

ConnectionStatus = Literal["untested", "connected", "error", "blocked", "disabled"]

ANTI_BOT_MARKERS = (
    "cf-turnstile",
    "g-recaptcha",
    "hcaptcha",
    "h-captcha",
    "verify you are human",
    "checking your browser before accessing",
    "attention required! | cloudflare",
    "enable javascript and cookies to continue",
)

LOGIN_WALL_MARKERS = (
    "sign in to continue",
    "log in to continue",
    "login required",
    "authentication required",
)

USER_AGENT = "RuruAssistant/0.1 (+https://github.com/ruru-assistant; authorized-source-check)"


@dataclass(frozen=True)
class AdapterMetadata:
    """Self-describing metadata for UI rendering and adapter discovery."""

    source_type: SourceType
    display_name: str
    description: str
    preferred_methods: list[str]
    setup_instructions: list[str]
    requires_bot_token: bool = False


@dataclass
class SourceTestResult:
    """Standardized result returned by every source adapter test."""

    ok: bool
    status: Literal["connected", "error", "blocked"]
    message: str
    http_status: int | None = None
    detected_format: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class SourceFetchResult:
    """Standardized collection payload returned by every source adapter during discovery."""

    ok: bool
    status: Literal["connected", "error", "blocked"]
    message: str
    items: list[RawCollectedJob] = field(default_factory=list)
    http_status: int | None = None
    transient_error: bool = False


def validate_public_http_url(raw_url: str) -> str:
    """Ensure URL uses http/https and does not target cloud metadata endpoints."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise AppException(
            message="Source URL is required.",
            status_code=422,
            code="invalid_source_url",
        )

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise AppException(
            message="Source URL must be a valid http:// or https:// URL.",
            status_code=422,
            code="invalid_source_url",
        )

    hostname = (parsed.hostname or "").strip().lower()
    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_link_local or ip.is_multicast:
            raise AppException(
                message="Link-local or multicast IP addresses are not permitted.",
                status_code=422,
                code="restricted_source_url",
            )
    except ValueError:
        pass

    return cleaned


def detect_restriction_or_captcha(http_status: int, body_text: str) -> str | None:
    """Detect CAPTCHAs, anti-bot gates, or login walls so we stop cleanly instead of bypassing."""
    if http_status in {401, 403, 429}:
        return (
            f"Source returned HTTP {http_status}. Access is restricted, rate-limited, or requires "
            "authorization. Ruru Assistant does not bypass website restrictions; use an official API or RSS feed."
        )

    lower_body = body_text[:15000].lower()
    for marker in ANTI_BOT_MARKERS:
        if marker in lower_body:
            return (
                "CAPTCHA or anti-bot verification detected. Ruru Assistant never bypasses CAPTCHAs "
                "or anti-bot gates; please configure an official API or RSS feed instead."
            )

    if any(marker in lower_body for marker in LOGIN_WALL_MARKERS) and re.search(
        r'<input[^>]+type=["\']password["\']', lower_body
    ):
        return (
            "Login wall detected on this page. Ruru Assistant does not bypass login protections; "
            "use an authorized API endpoint or public feed."
        )

    return None


def fetch_authorized_url(url: str) -> httpx.Response:
    """Perform a single compliant HTTP GET check with conservative headers and timeouts."""
    settings = get_settings()
    timeout = httpx.Timeout(
        connect=3.0,
        read=float(settings.source_test_timeout_seconds),
        write=5.0,
        pool=3.0,
    )
    return httpx.get(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.8",
        },
        follow_redirects=True,
        timeout=timeout,
    )


class BaseSourceAdapter(ABC):
    """Common interface implemented by every job source adapter."""

    metadata: AdapterMetadata

    def validate_url(self, url: str) -> str:
        """Validate and normalize the source URL for this adapter."""
        return validate_public_http_url(url)

    def validate_config(
        self,
        url: str,
        config: dict[str, Any] | None,
        bot_token: str | None = None,
    ) -> dict[str, Any]:
        """Validate and sanitize adapter-specific configuration."""
        _ = (url, bot_token)
        return dict(config or {})

    @abstractmethod
    def test_connection(
        self,
        url: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceTestResult:
        """Verify reachability and compatibility without running scheduled job extraction."""

    @abstractmethod
    def fetch_jobs(
        self,
        url: str,
        source_name: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceFetchResult:
        """Collect job listings from this source using authorized access methods."""
