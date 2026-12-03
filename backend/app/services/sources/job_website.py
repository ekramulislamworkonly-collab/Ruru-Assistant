from datetime import datetime, timezone
import json
import re
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from app.services.discovery.extractor import RawCollectedJob
from app.services.sources.base import (
    AdapterMetadata,
    BaseSourceAdapter,
    SourceFetchResult,
    SourceTestResult,
    detect_restriction_or_captcha,
    fetch_authorized_url,
)
from app.services.sources.rss_feed import (
    extract_jobs_from_rss_xml,
    parse_rss_or_atom_summary,
)

FEED_LINK_RE = re.compile(
    r'<link[^>]+rel=["\']alternate["\'][^>]+type=["\']application/(?:rss|atom)\+xml["\'][^>]+href=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
JSON_LD_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)


def _parse_iso_or_epoch(val: Any) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        ts = val / 1000.0 if val > 10_000_000_000 else float(val)
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    if isinstance(val, str) and val.strip():
        try:
            dt = datetime.fromisoformat(val.strip().replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _extract_from_json_payload(
    payload: Any,
    url: str,
    source_name: str,
    limit: int = 50,
) -> list[RawCollectedJob]:
    """Normalize public JSON API payloads (Remotive, Arbeitnow, Greenhouse, Lever, generic lists)."""
    raw_list: list[dict[str, Any]] = []
    if isinstance(payload, list):
        raw_list = [item for item in payload if isinstance(item, dict)]
    elif isinstance(payload, dict):
        for key in ("jobs", "data", "results", "items", "postings"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                raw_list = [item for item in candidate if isinstance(item, dict)]
                break

    fallback_company = urlparse(url).netloc or source_name
    items: list[RawCollectedJob] = []

    for entry in raw_list[:limit]:
        title = str(entry.get("title") or entry.get("text") or entry.get("name") or "").strip()
        app_url = str(
            entry.get("url")
            or entry.get("absolute_url")
            or entry.get("hostedUrl")
            or entry.get("apply_url")
            or entry.get("link")
            or ""
        ).strip()
        if not title or not app_url:
            continue

        # Handle nested company or Lever/Greenhouse structures
        company_raw = entry.get("company_name") or entry.get("company")
        if isinstance(company_raw, dict):
            company_name = str(company_raw.get("name") or fallback_company)
        elif isinstance(company_raw, str) and company_raw.strip():
            company_name = company_raw.strip()
        else:
            company_name = fallback_company

        categories = entry.get("categories") if isinstance(entry.get("categories"), dict) else {}
        loc_raw = entry.get("candidate_required_location") or entry.get("location") or categories.get("location")
        if isinstance(loc_raw, dict):
            location = str(loc_raw.get("name") or "").strip() or None
        elif isinstance(loc_raw, str):
            location = loc_raw.strip() or None
        else:
            location = None
        if not location and entry.get("remote") is True:
            location = "Remote"

        emp_type = entry.get("job_type") or categories.get("commitment")
        if not emp_type and isinstance(entry.get("job_types"), list) and entry["job_types"]:
            emp_type = str(entry["job_types"][0])

        raw_tags = entry.get("tags") if isinstance(entry.get("tags"), list) else []
        tags = [str(t).strip() for t in raw_tags if str(t).strip()]

        description = str(
            entry.get("description")
            or entry.get("descriptionPlain")
            or entry.get("content")
            or entry.get("summary")
            or title
        )
        salary = str(entry.get("salary") or "").strip() or None
        pub_dt = _parse_iso_or_epoch(
            entry.get("publication_date")
            or entry.get("updated_at")
            or entry.get("created_at")
            or entry.get("createdAt")
        )
        external_id = str(entry.get("id") or entry.get("slug") or app_url)

        items.append(
            RawCollectedJob(
                title=title,
                company_name=company_name,
                description=description,
                application_url=app_url,
                external_job_id=external_id,
                location=location,
                employment_type=str(emp_type) if emp_type else None,
                salary=salary,
                tags=tags,
                published_at=pub_dt,
            )
        )

    return items


def _extract_json_ld_jobs(html_text: str, page_url: str, source_name: str) -> list[RawCollectedJob]:
    """Extract schema.org JobPosting JSON-LD blocks embedded in public career pages."""
    items: list[RawCollectedJob] = []
    for raw_block in JSON_LD_RE.findall(html_text):
        try:
            parsed = json.loads(raw_block.strip())
        except json.JSONDecodeError:
            continue

        candidates = parsed if isinstance(parsed, list) else [parsed]
        for obj in candidates:
            if not isinstance(obj, dict) or obj.get("@type") != "JobPosting":
                continue
            title = str(obj.get("title") or "").strip()
            if not title:
                continue
            org = obj.get("hiringOrganization")
            company = (
                str(org.get("name") or source_name)
                if isinstance(org, dict)
                else str(org or source_name)
            )
            app_url = str(obj.get("url") or page_url).strip()
            loc = obj.get("jobLocation")
            location = None
            if isinstance(loc, dict):
                addr = loc.get("address")
                if isinstance(addr, dict):
                    parts = [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")]
                    location = ", ".join(str(p) for p in parts if p) or None
            items.append(
                RawCollectedJob(
                    title=title,
                    company_name=company,
                    description=str(obj.get("description") or title),
                    application_url=app_url,
                    location=location,
                    employment_type=str(obj.get("employmentType") or "") or None,
                    application_deadline=str(obj.get("validThrough") or "") or None,
                    published_at=_parse_iso_or_epoch(obj.get("datePosted")),
                )
            )
    return items


def probe_web_or_api_source(url: str, context_label: str) -> SourceTestResult:
    """Shared compliant probe prioritizing official JSON APIs and RSS/Atom feeds."""
    try:
        response = fetch_authorized_url(url)
    except httpx.HTTPError as exc:
        return SourceTestResult(
            ok=False,
            status="error",
            message=f"Connection error reaching {context_label}: {exc.__class__.__name__}.",
        )

    restriction = detect_restriction_or_captcha(response.status_code, response.text)
    if restriction:
        return SourceTestResult(
            ok=False,
            status="blocked",
            message=restriction,
            http_status=response.status_code,
        )

    if response.status_code >= 400:
        return SourceTestResult(
            ok=False,
            status="error",
            message=f"{context_label} returned HTTP {response.status_code}.",
            http_status=response.status_code,
        )

    content_type = (response.headers.get("content-type") or "").lower()

    if "json" in content_type or response.text.lstrip().startswith(("{", "[")):
        try:
            payload = response.json()
            item_hint = (
                len(payload)
                if isinstance(payload, list)
                else len(payload.get("jobs", payload.get("data", [])))
                if isinstance(payload, dict)
                and isinstance(payload.get("jobs", payload.get("data")), list)
                else None
            )
            detail_msg = f" ({item_hint} records visible)" if item_hint is not None else ""
            return SourceTestResult(
                ok=True,
                status="connected",
                message=f"Official JSON API reachable{detail_msg}.",
                http_status=response.status_code,
                detected_format="json_api",
                details={"record_count_hint": item_hint},
            )
        except ValueError:
            pass

    parsed_feed = parse_rss_or_atom_summary(response.text)
    if parsed_feed is not None:
        feed_format, item_count = parsed_feed
        return SourceTestResult(
            ok=True,
            status="connected",
            message=f"RSS/Atom feed detected ({item_count} entries).",
            http_status=response.status_code,
            detected_format=feed_format,
            details={"item_count": item_count},
        )

    discovered_feeds = [urljoin(url, match) for match in FEED_LINK_RE.findall(response.text[:30000])]
    if discovered_feeds:
        return SourceTestResult(
            ok=True,
            status="connected",
            message=f"Public page reachable with {len(discovered_feeds)} advertised RSS/Atom feed(s).",
            http_status=response.status_code,
            detected_format="html_with_rss",
            details={"discovered_feeds": discovered_feeds[:3]},
        )

    return SourceTestResult(
        ok=True,
        status="connected",
        message=f"Public {context_label} reachable (HTTP {response.status_code}). Prefer official API/RSS URLs if available.",
        http_status=response.status_code,
        detected_format="html",
    )


def fetch_web_or_api_jobs(
    url: str,
    source_name: str,
    context_label: str,
) -> SourceFetchResult:
    """Shared compliant job fetcher for JSON APIs, RSS feeds, and public JobPosting HTML pages."""
    try:
        response = fetch_authorized_url(url)
    except httpx.HTTPError as exc:
        return SourceFetchResult(
            ok=False,
            status="error",
            message=f"Transient connection error reaching {context_label}: {exc.__class__.__name__}.",
            transient_error=True,
        )

    restriction = detect_restriction_or_captcha(response.status_code, response.text)
    if restriction:
        return SourceFetchResult(
            ok=False,
            status="blocked",
            message=restriction,
            http_status=response.status_code,
        )

    if response.status_code >= 500:
        return SourceFetchResult(
            ok=False,
            status="error",
            message=f"{context_label} returned HTTP {response.status_code}.",
            http_status=response.status_code,
            transient_error=True,
        )

    if response.status_code >= 400:
        return SourceFetchResult(
            ok=False,
            status="error",
            message=f"{context_label} returned HTTP {response.status_code}.",
            http_status=response.status_code,
        )

    content_type = (response.headers.get("content-type") or "").lower()

    if "json" in content_type or response.text.lstrip().startswith(("{", "[")):
        try:
            payload = response.json()
            items = _extract_from_json_payload(payload, url=url, source_name=source_name)
            return SourceFetchResult(
                ok=True,
                status="connected",
                message=f"Collected {len(items)} job listings from JSON API.",
                items=items,
                http_status=response.status_code,
            )
        except ValueError:
            pass

    if parse_rss_or_atom_summary(response.text) is not None:
        items = extract_jobs_from_rss_xml(response.text, source_name=source_name)
        return SourceFetchResult(
            ok=True,
            status="connected",
            message=f"Collected {len(items)} job listings from RSS/Atom feed.",
            items=items,
            http_status=response.status_code,
        )

    # Check if HTML advertises an official RSS/Atom feed
    discovered_feeds = [urljoin(url, match) for match in FEED_LINK_RE.findall(response.text[:30000])]
    if discovered_feeds:
        try:
            feed_resp = fetch_authorized_url(discovered_feeds[0])
            if feed_resp.status_code < 400 and parse_rss_or_atom_summary(feed_resp.text) is not None:
                items = extract_jobs_from_rss_xml(feed_resp.text, source_name=source_name)
                return SourceFetchResult(
                    ok=True,
                    status="connected",
                    message=f"Collected {len(items)} jobs from advertised RSS feed.",
                    items=items,
                    http_status=feed_resp.status_code,
                )
        except httpx.HTTPError:
            pass

    json_ld_items = _extract_json_ld_jobs(response.text, page_url=url, source_name=source_name)
    if json_ld_items:
        return SourceFetchResult(
            ok=True,
            status="connected",
            message=f"Collected {len(json_ld_items)} structured JobPosting listings.",
            items=json_ld_items,
            http_status=response.status_code,
        )

    return SourceFetchResult(
        ok=True,
        status="connected",
        message="Page reachable, but no structured API, RSS feed, or JobPosting schema was found.",
        items=[],
        http_status=response.status_code,
    )


class JobWebsiteAdapter(BaseSourceAdapter):
    """Adapter for job boards and aggregators prioritizing official APIs and RSS feeds."""

    metadata = AdapterMetadata(
        source_type="job_website",
        display_name="Job Website",
        description="Public job boards and aggregators using official APIs, RSS feeds, or open pages.",
        preferred_methods=["Official JSON API", "RSS / Atom Feed", "Open Public Board"],
        setup_instructions=[
            "Prefer official public APIs (e.g. Remotive API, Arbeitnow API) or RSS URLs when available.",
            "Sites gated by CAPTCHAs, Cloudflare challenges, or mandatory login walls are flagged as restricted and never bypassed.",
        ],
    )

    def test_connection(
        self,
        url: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceTestResult:
        _ = (config, bot_token)
        return probe_web_or_api_source(url, "job website")

    def fetch_jobs(
        self,
        url: str,
        source_name: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceFetchResult:
        _ = (config, bot_token)
        return fetch_web_or_api_jobs(url, source_name=source_name, context_label="job website")
