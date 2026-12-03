from datetime import datetime, timezone
import html
import re
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.services.discovery.extractor import RawCollectedJob, clean_html_to_text
from app.services.sources.base import (
    USER_AGENT,
    AdapterMetadata,
    BaseSourceAdapter,
    SourceFetchResult,
    SourceTestResult,
)

TELEGRAM_HANDLE_RE = re.compile(r"^@[A-Za-z0-9_]{4,}$")
TELEGRAM_NUMERIC_ID_RE = re.compile(r"^-?\d{5,20}$")
URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>()\"']+", re.IGNORECASE)
TG_CHANNEL_TITLE_RE = re.compile(
    r'<div class="tgme_channel_info_header_title"[^>]*>\s*<span[^>]*>(.*?)</span>',
    re.IGNORECASE | re.DOTALL,
)
TG_OG_TITLE_RE = re.compile(
    r'<meta\s+property=["\']og:title["\']\s+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
TG_MESSAGE_BLOCK_RE = re.compile(
    r'<div class="tgme_widget_message[^"]*"[^>]*data-post="([^"]+)"(.*?)(?=<div class="tgme_widget_message_wrap|$)',
    re.IGNORECASE | re.DOTALL,
)
TG_MESSAGE_TEXT_RE = re.compile(
    r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
    re.IGNORECASE | re.DOTALL,
)
TG_MESSAGE_DATE_RE = re.compile(
    r'<a class="tgme_widget_message_date"[^>]*href="([^"]+)"[^>]*>\s*<time[^>]*datetime="([^"]+)"',
    re.IGNORECASE | re.DOTALL,
)
TG_HREF_RE = re.compile(r'href="(https?://[^"]+)"', re.IGNORECASE)


def normalize_telegram_target(raw_url: str, config: dict[str, Any] | None = None) -> tuple[str, str]:
    """Return (canonical_url, bot_api_chat_id) from a t.me URL, @channel, or numeric chat ID."""
    cfg = config or {}
    explicit_chat_id = str(cfg.get("chat_id") or "").strip()
    cleaned = raw_url.strip()

    if TELEGRAM_HANDLE_RE.match(cleaned):
        username = cleaned[1:]
        return f"https://t.me/{username}", explicit_chat_id or cleaned

    if TELEGRAM_NUMERIC_ID_RE.match(cleaned):
        return f"https://t.me/c/{cleaned.lstrip('-')}", explicit_chat_id or cleaned

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() in {"http", "https"} and (parsed.hostname or "").lower() in {
        "t.me",
        "www.t.me",
        "telegram.me",
    }:
        segments = [seg for seg in parsed.path.split("/") if seg]
        if segments:
            slug = segments[0]
            if slug == "s" and len(segments) >= 2:
                slug = segments[1]
            if slug.startswith("+") or slug == "joinchat":
                if not explicit_chat_id:
                    return cleaned, ""
                return cleaned, explicit_chat_id
            return f"https://t.me/{slug}", explicit_chat_id or f"@{slug}"

    raise AppException(
        message="Telegram source URL must be a valid https://t.me/<channel> link or @channel_username.",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        code="invalid_telegram_url",
    )


def _public_preview_url(canonical_url: str, chat_id: str) -> str | None:
    """Return Telegram's official public web preview URL (t.me/s/<username>) if channel is public."""
    if chat_id.startswith("@"):
        return f"https://t.me/s/{chat_id[1:]}"
    parsed = urlparse(canonical_url)
    segments = [seg for seg in parsed.path.split("/") if seg]
    if segments and segments[0] not in {"c", "joinchat"} and not segments[0].startswith("+"):
        slug = segments[1] if segments[0] == "s" and len(segments) >= 2 else segments[0]
        return f"https://t.me/s/{slug}"
    return None


def _fetch_public_preview_page(preview_url: str) -> httpx.Response:
    settings = get_settings()
    timeout = httpx.Timeout(
        connect=3.0,
        read=float(settings.source_test_timeout_seconds),
        write=5.0,
        pool=3.0,
    )
    return httpx.get(
        preview_url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
        follow_redirects=True,
        timeout=timeout,
    )


def _extract_public_channel_jobs(
    html_text: str,
    source_name: str,
) -> tuple[str, list[RawCollectedJob]]:
    """Parse public Telegram channel web preview HTML into RawCollectedJob entries."""
    title_match = TG_CHANNEL_TITLE_RE.search(html_text) or TG_OG_TITLE_RE.search(html_text)
    channel_title = (
        clean_html_to_text(html.unescape(title_match.group(1))) if title_match else source_name
    )

    jobs: list[RawCollectedJob] = []
    for post_id, block_html in TG_MESSAGE_BLOCK_RE.findall(html_text):
        text_match = TG_MESSAGE_TEXT_RE.search(block_html)
        if not text_match:
            continue

        raw_msg_html = text_match.group(1)
        # Preserve newlines from <br> tags before stripping HTML
        formatted_html = re.sub(r"<br\s*/?>", "\n", raw_msg_html, flags=re.IGNORECASE)
        clean_text = clean_html_to_text(formatted_html)
        if not clean_text:
            continue

        date_match = TG_MESSAGE_DATE_RE.search(block_html)
        post_url = date_match.group(1) if date_match else f"https://t.me/{post_id}"
        pub_dt = None
        if date_match:
            try:
                pub_dt = datetime.fromisoformat(date_match.group(2).replace("Z", "+00:00"))
            except ValueError:
                pub_dt = None

        # Prefer external apply links found inside the message body over the t.me post link
        hrefs = TG_HREF_RE.findall(raw_msg_html)
        external_links = [
            href for href in hrefs if not urlparse(href).netloc.lower().endswith("t.me")
        ]
        app_url = external_links[0] if external_links else post_url

        lines = [line.strip() for line in clean_text.splitlines() if line.strip()]
        job_title = lines[0][:250] if lines else f"Post {post_id}"

        jobs.append(
            RawCollectedJob(
                title=job_title,
                company_name=channel_title or source_name,
                description=clean_text,
                application_url=app_url,
                external_job_id=f"tg_web:{post_id}",
                published_at=pub_dt,
            )
        )

    return channel_title, jobs


class TelegramAdapter(BaseSourceAdapter):
    """Telegram integration supporting public joined channels (no token) and Bot API channels."""

    metadata = AdapterMetadata(
        source_type="telegram",
        display_name="Telegram Group / Channel",
        description=(
            "Supports any public Telegram channel you joined (no Bot Token required) as well as "
            "channels/groups connected via an official @BotFather Bot Token."
        ),
        preferred_methods=[
            "Public Telegram Channel Preview (t.me/s/) — No token needed",
            "Telegram Bot API (for your own channels or groups with a bot)",
        ],
        requires_bot_token=False,
        setup_instructions=[
            "For PUBLIC channels you joined (even if you do not own them): simply paste the channel link (e.g. https://t.me/channel_name) and leave Bot Token blank.",
            "For PRIVATE groups/channels you own or administer: create a free bot via @BotFather, add it to the group/channel, and paste the Bot Token.",
            "For PRIVATE channels you only joined as a member: Telegram restricts unauthenticated access; forward relevant posts to your own private channel with your bot or use a public channel feed.",
        ],
    )

    def validate_url(self, url: str) -> str:
        canonical, _ = normalize_telegram_target(url)
        return canonical

    def validate_config(
        self,
        url: str,
        config: dict[str, Any] | None,
        bot_token: str | None = None,
    ) -> dict[str, Any]:
        _ = bot_token
        canonical, chat_id = normalize_telegram_target(url, config)
        sanitized = dict(config or {})
        if chat_id:
            sanitized["chat_id"] = chat_id
        sanitized["canonical_url"] = canonical
        return sanitized

    def test_connection(
        self,
        url: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceTestResult:
        settings = get_settings()
        token = (bot_token or settings.telegram_bot_token or "").strip()
        canonical_url, chat_id = normalize_telegram_target(url, config)

        # 1. If Bot Token is configured, verify via official Telegram Bot API
        if token and chat_id:
            timeout = httpx.Timeout(
                connect=3.0,
                read=float(settings.source_test_timeout_seconds),
                write=5.0,
                pool=3.0,
            )
            try:
                response = httpx.get(
                    f"https://api.telegram.org/bot{token}/getChat",
                    params={"chat_id": chat_id},
                    timeout=timeout,
                )
            except httpx.HTTPError as exc:
                return SourceTestResult(
                    ok=False,
                    status="error",
                    message=f"Unable to reach Telegram Bot API: {exc.__class__.__name__}.",
                )

            try:
                payload = response.json()
            except ValueError:
                return SourceTestResult(
                    ok=False,
                    status="error",
                    message=f"Telegram Bot API returned unexpected non-JSON status {response.status_code}.",
                    http_status=response.status_code,
                )

            if response.status_code >= 400 or not payload.get("ok"):
                desc = payload.get("description") or f"HTTP {response.status_code}"
                status_kind = "blocked" if response.status_code in {401, 403} else "error"
                return SourceTestResult(
                    ok=False,
                    status=status_kind,
                    message=f"Telegram Bot API check failed: {desc}",
                    http_status=response.status_code,
                )

            chat = payload.get("result") or {}
            chat_title = chat.get("title") or chat.get("username") or chat_id
            chat_type = chat.get("type") or "channel"
            return SourceTestResult(
                ok=True,
                status="connected",
                message=f"Authorized Telegram {chat_type} verified via Bot API: {chat_title}.",
                http_status=response.status_code,
                detected_format="telegram_bot_api",
                details={"chat_id": str(chat.get("id") or chat_id), "chat_title": chat_title},
            )

        # 2. Otherwise check Telegram's official public web preview (for joined public channels)
        preview_url = _public_preview_url(canonical_url, chat_id)
        if not preview_url:
            return SourceTestResult(
                ok=False,
                status="blocked",
                message=(
                    "Private Telegram invite links cannot be read without a Bot Token + numeric Chat ID. "
                    "Use a public channel URL (t.me/channel_name), or forward posts to a channel where your bot is added."
                ),
            )

        try:
            response = _fetch_public_preview_page(preview_url)
        except httpx.HTTPError as exc:
            return SourceTestResult(
                ok=False,
                status="error",
                message=f"Unable to reach Telegram public preview: {exc.__class__.__name__}.",
            )

        if response.status_code >= 400:
            return SourceTestResult(
                ok=False,
                status="error",
                message=f"Telegram public preview returned HTTP {response.status_code}.",
                http_status=response.status_code,
            )

        channel_title, posts = _extract_public_channel_jobs(response.text, source_name=chat_id)
        if not posts:
            return SourceTestResult(
                ok=False,
                status="blocked",
                message=(
                    "No public channel messages are exposed at t.me/s/ for this link (it may be a private "
                    "group/channel or web preview is disabled). Ruru Assistant does not bypass private Telegram "
                    "restrictions — forward posts to your own bot channel or use a public channel."
                ),
                http_status=response.status_code,
            )

        return SourceTestResult(
            ok=True,
            status="connected",
            message=f"Public Telegram channel verified: {channel_title} ({len(posts)} recent posts visible).",
            http_status=response.status_code,
            detected_format="telegram_public_preview",
            details={"channel_title": channel_title, "post_count": len(posts)},
        )

    def fetch_jobs(
        self,
        url: str,
        source_name: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceFetchResult:
        settings = get_settings()
        token = (bot_token or settings.telegram_bot_token or "").strip()
        canonical_url, chat_id = normalize_telegram_target(url, config)

        # 1. Bot API path when Bot Token is configured
        if token and chat_id:
            timeout = httpx.Timeout(
                connect=3.0,
                read=float(settings.source_test_timeout_seconds),
                write=5.0,
                pool=3.0,
            )
            try:
                response = httpx.get(
                    f"https://api.telegram.org/bot{token}/getUpdates",
                    params={"limit": 50, "allowed_updates": '["message","channel_post"]'},
                    timeout=timeout,
                )
            except httpx.HTTPError as exc:
                return SourceFetchResult(
                    ok=False,
                    status="error",
                    message=f"Transient error reaching Telegram Bot API: {exc.__class__.__name__}.",
                    transient_error=True,
                )

            try:
                payload = response.json()
            except ValueError:
                return SourceFetchResult(
                    ok=False,
                    status="error",
                    message=f"Telegram Bot API returned HTTP {response.status_code}.",
                    http_status=response.status_code,
                )

            if response.status_code >= 400 or not payload.get("ok"):
                desc = payload.get("description") or f"HTTP {response.status_code}"
                status_kind = "blocked" if response.status_code in {401, 403} else "error"
                return SourceFetchResult(
                    ok=False,
                    status=status_kind,
                    message=f"Telegram Bot API fetch failed: {desc}",
                    http_status=response.status_code,
                )

            target_lower = chat_id.lower()
            items: list[RawCollectedJob] = []
            for upd in payload.get("result", []):
                msg = upd.get("channel_post") or upd.get("message")
                if not isinstance(msg, dict):
                    continue
                chat = msg.get("chat") or {}
                msg_chat_id = str(chat.get("id") or "")
                msg_username = f"@{chat['username']}".lower() if chat.get("username") else ""
                if target_lower not in {msg_chat_id.lower(), msg_username}:
                    continue

                text = str(msg.get("text") or msg.get("caption") or "").strip()
                if not text:
                    continue

                lines = [line.strip() for line in text.splitlines() if line.strip()]
                title = lines[0][:250]
                urls = URL_IN_TEXT_RE.findall(text)
                msg_id = msg.get("message_id")
                fallback_msg_url = f"{canonical_url}/{msg_id}" if msg_id else canonical_url
                app_url = urls[0].rstrip(".,)") if urls else fallback_msg_url
                pub_dt = (
                    datetime.fromtimestamp(msg["date"], tz=timezone.utc)
                    if isinstance(msg.get("date"), (int, float))
                    else None
                )

                items.append(
                    RawCollectedJob(
                        title=title,
                        company_name=str(chat.get("title") or source_name),
                        description=text,
                        application_url=app_url,
                        external_job_id=f"tg:{msg_chat_id}:{msg_id}",
                        published_at=pub_dt,
                    )
                )

            return SourceFetchResult(
                ok=True,
                status="connected",
                message=f"Collected {len(items)} posts from Telegram Bot API.",
                items=items,
                http_status=response.status_code,
            )

        # 2. Public Telegram channel web preview path (no Bot Token required!)
        preview_url = _public_preview_url(canonical_url, chat_id)
        if not preview_url:
            return SourceFetchResult(
                ok=False,
                status="blocked",
                message=(
                    "Private Telegram invite links require a Bot Token + Chat ID. Use a public "
                    "channel URL (t.me/channel_name) or forward posts to your own bot channel."
                ),
            )

        try:
            response = _fetch_public_preview_page(preview_url)
        except httpx.HTTPError as exc:
            return SourceFetchResult(
                ok=False,
                status="error",
                message=f"Transient error reaching Telegram public preview: {exc.__class__.__name__}.",
                transient_error=True,
            )

        if response.status_code >= 500:
            return SourceFetchResult(
                ok=False,
                status="error",
                message=f"Telegram public preview returned HTTP {response.status_code}.",
                http_status=response.status_code,
                transient_error=True,
            )

        if response.status_code >= 400:
            return SourceFetchResult(
                ok=False,
                status="error",
                message=f"Telegram public preview returned HTTP {response.status_code}.",
                http_status=response.status_code,
            )

        _, posts = _extract_public_channel_jobs(response.text, source_name=source_name)
        if not posts:
            return SourceFetchResult(
                ok=False,
                status="blocked",
                message=(
                    "No public channel messages found at t.me/s/. Private groups/channels you joined "
                    "without public preview require forwarding posts to your own bot channel."
                ),
                http_status=response.status_code,
            )

        return SourceFetchResult(
            ok=True,
            status="connected",
            message=f"Collected {len(posts)} posts from public Telegram channel.",
            items=posts,
            http_status=response.status_code,
        )
