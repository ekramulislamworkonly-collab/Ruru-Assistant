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


class CompanyCareerPageAdapter(BaseSourceAdapter):
    """Adapter for company career portals and official ATS JSON boards (Greenhouse, Lever, Ashby)."""

    metadata = AdapterMetadata(
        source_type="company_career_page",
        display_name="Company Career Page",
        description="Official company career portals or public ATS APIs (Greenhouse, Lever, Ashby).",
        preferred_methods=["Official ATS JSON API", "Public Career Feed", "Open Careers Page"],
        setup_instructions=[
            "You can supply a company's public ATS JSON API (e.g. Greenhouse boards API or Lever postings API) or its public careers URL.",
            "Authenticated internal portals and anti-bot protected pages are flagged without bypassing access controls.",
        ],
    )

    def test_connection(
        self,
        url: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceTestResult:
        _ = (config, bot_token)
        return probe_web_or_api_source(url, "company career page")

    def fetch_jobs(
        self,
        url: str,
        source_name: str,
        config: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> SourceFetchResult:
        _ = (config, bot_token)
        return fetch_web_or_api_jobs(
            url,
            source_name=source_name,
            context_label="company career page",
        )
