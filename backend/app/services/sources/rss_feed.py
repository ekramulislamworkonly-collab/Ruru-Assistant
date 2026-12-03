from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
from typing import Any
import xml.etree.ElementTree as ET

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


def parse_rss_or_atom_summary(xml_text: str) -> tuple[str, int] | None:
    """Validate RSS 2.0 / Atom / RDF XML and return (feed_format, item_count)."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError:
        return None

    tag_name = root.tag.split("}")[-1].lower()
    if tag_name == "rss":
        items = root.findall("./channel/item")
        return "rss", len(items)
    if tag_name == "feed":
        entries = [el for el in root if el.tag.split("}")[-1].lower() == "entry"]
        return "atom", len(entries)
    if tag_name == "rdf":
        items = [el for el in root if el.tag.split("}")[-1].lower() == "item"]
        return "rdf", len(items)
    return None


def _parse_datetime(raw: str | None) -> datetime | None:
    if not raw or not raw.strip():
        return None
    val = raw.strip()
    try:
        dt = parsedate_to_datetime(val)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _split_title_company(raw_title: str, fallback_company: str) -> tuple[str, str]:
    """Extract (title, company) from common RSS headline formats like 'Role at Company' or 'Company: Role'."""
    cleaned = raw_title.strip()
    if " at " in cleaned:
        left, _, right = cleaned.rpartition(" at ")
        if left.strip() and right.strip():
            return left.strip(), right.strip()
    if ": " in cleaned:
        left, _, right = cleaned.partition(": ")
        if left.strip() and right.strip() and len(left.split()) <= 4:
            return right.strip(), left.strip()
    return cleaned, fallback_company


def _child_text(element: ET.Element, *names: str) -> str:
    lower_names = {n.lower() for n in names}
    for child in element:
        local = child.tag.split("}")[-1].lower()
        if local in lower_names and child.text and child.text.strip():
            return child.text.strip()
    return ""


def extract_jobs_from_rss_xml(
    xml_text: str,
    source_name: str,
    limit: int = 50,
) -> list[RawCollectedJob]:
    """Extract RawCollectedJob items from RSS 2.0 or Atom XML."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError:
        return []

    tag_name = root.tag.split("}")[-1].lower()
    jobs: list[RawCollectedJob] = []

    if tag_name in {"rss", "rdf"}:
        channel_title = _child_text(root.find("./channel") or root, "title") or source_name
        elements = (
            root.findall("./channel/item")
            if tag_name == "rss"
            else [el for el in root if el.tag.split("}")[-1].lower() == "item"]
        )
        for item in elements[:limit]:
            raw_title = _child_text(item, "title")
            link = _child_text(item, "link")
            if not raw_title or not link:
                continue
            explicit_company = _child_text(item, "company", "author", "creator")
            title, company = (
                (raw_title, explicit_company)
                if explicit_company
                else _split_title_company(raw_title, channel_title)
            )
            description = _child_text(item, "encoded", "description", "summary")
            location = _child_text(item, "location", "region") or None
            job_type = _child_text(item, "type", "job_type") or None
            pub_date = _parse_datetime(_child_text(item, "pubDate", "date"))
            guid = _child_text(item, "guid") or link
            categories = [
                el.text.strip()
                for el in item
                if el.tag.split("}")[-1].lower() == "category" and el.text and el.text.strip()
            ]
            jobs.append(
                RawCollectedJob(
                    title=title,
                    company_name=company,
                    description=description or raw_title,
                    application_url=link,
                    external_job_id=guid,
                    location=location,
                    employment_type=job_type,
                    tags=categories,
                    published_at=pub_date,
                )
            )
    elif tag_name == "feed":
        feed_title = _child_text(root, "title") or source_name
        entries = [el for el in root if el.tag.split("}")[-1].lower() == "entry"]
        for entry in entries[:limit]:
            raw_title = _child_text(entry, "title")
            link = ""
            for child in entry:
                if child.tag.split("}")[-1].lower() == "link":
                    href = child.attrib.get("href")
                    rel = child.attrib.get("rel", "alternate")
                    if href and rel in {"alternate", ""}:
                        link = href.strip()
                        break
            if not raw_title or not link:
                continue

            author_el = next(
                (el for el in entry if el.tag.split("}")[-1].lower() == "author"),
                None,
            )
            author_name = _child_text(author_el, "name") if author_el is not None else ""
            title, company = (
                (raw_title, author_name)
                if author_name
                else _split_title_company(raw_title, feed_title)
            )
            description = _child_text(entry, "content", "summary")
            pub_date = _parse_datetime(_child_text(entry, "published", "updated"))
            entry_id = _child_text(entry, "id") or link
            categories = [
                el.attrib.get("term", "").strip()
                for el in entry
                if el.tag.split("}")[-1].lower() == "category" and el.attrib.get("term")
            ]
            jobs.append(
                RawCollectedJob(
                    title=title,
                    company_name=company,
                    description=description or raw_title,
                    application_url=link,
                    external_job_id=entry_id,
                    tags=categories,
                    published_at=pub_date,
                )
            )

    return jobs


class RssFeedAdapter(BaseSourceAdapter):
    """Adapter for RSS 2.0 and Atom job feeds."""

    metadata = AdapterMetadata(
        source_type="rss_feed",
        display_name="RSS / Atom Feed",
        description="Official RSS 2.0 or Atom XML feeds published by job boards or companies.",
        preferred_methods=["RSS 2.0 XML", "Atom XML"],
        setup_instructions=[
            "Paste a direct RSS or Atom feed URL (e.g., https://remotive.com/remote-jobs/feed).",
            "Test Connection verifies valid XML feed structure and item count without downloading full history.",
        ],
    )

    def test_connection(
        self,
        url: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceTestResult:
        _ = (config, bot_token)
        try:
            response = fetch_authorized_url(url)
        except httpx.HTTPError as exc:
            return SourceTestResult(
                ok=False,
                status="error",
                message=f"Connection error while fetching feed: {exc.__class__.__name__}.",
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
                message=f"Feed endpoint returned HTTP {response.status_code}.",
                http_status=response.status_code,
            )

        parsed = parse_rss_or_atom_summary(response.text)
        if parsed is None:
            return SourceTestResult(
                ok=False,
                status="error",
                message="Endpoint did not return valid RSS or Atom XML.",
                http_status=response.status_code,
            )

        feed_format, item_count = parsed
        return SourceTestResult(
            ok=True,
            status="connected",
            message=f"Valid {feed_format.upper()} feed reachable ({item_count} items detected).",
            http_status=response.status_code,
            detected_format=feed_format,
            details={"item_count": item_count},
        )

    def fetch_jobs(
        self,
        url: str,
        source_name: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceFetchResult:
        _ = (config, bot_token)
        try:
            response = fetch_authorized_url(url)
        except httpx.HTTPError as exc:
            return SourceFetchResult(
                ok=False,
                status="error",
                message=f"Transient connection error fetching feed: {exc.__class__.__name__}.",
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
                message=f"Feed server returned HTTP {response.status_code}.",
                http_status=response.status_code,
                transient_error=True,
            )

        if response.status_code >= 400:
            return SourceFetchResult(
                ok=False,
                status="error",
                message=f"Feed returned HTTP {response.status_code}.",
                http_status=response.status_code,
            )

        if parse_rss_or_atom_summary(response.text) is None:
            return SourceFetchResult(
                ok=False,
                status="error",
                message="Feed did not return valid RSS or Atom XML.",
                http_status=response.status_code,
            )

        items = extract_jobs_from_rss_xml(response.text, source_name=source_name)
        return SourceFetchResult(
            ok=True,
            status="connected",
            message=f"Collected {len(items)} job listings from RSS/Atom feed.",
            items=items,
            http_status=response.status_code,
        )
