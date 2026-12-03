from typing import Any

from app.services.sources.base import (
    AdapterMetadata,
    BaseSourceAdapter,
    SourceFetchResult,
    SourceTestResult,
)
from app.services.sources.job_website import (
    fetch_web_or_api_jobs,
    probe_web_or_api_source,
)


class OtherSourceAdapter(BaseSourceAdapter):
    """Adapter for custom authorized APIs, JSON feeds, or other supported public sources."""

    metadata = AdapterMetadata(
        source_type="other",
        display_name="Other Supported Source",
        description="Custom authorized JSON endpoints, webhooks, or structured public feeds.",
        preferred_methods=["Authorized JSON API", "XML / Atom Feed"],
        setup_instructions=[
            "Provide any authorized HTTP/HTTPS JSON or XML feed URL.",
            "Ruru Assistant verifies reachability without bypassing authentication or access restrictions.",
        ],
    )

    def test_connection(
        self,
        url: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceTestResult:
        _ = (config, bot_token)
        return probe_web_or_api_source(url, "custom source")

    def fetch_jobs(
        self,
        url: str,
        source_name: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceFetchResult:
        _ = (config, bot_token)
        return fetch_web_or_api_jobs(url, source_name=source_name, context_label="custom source")
