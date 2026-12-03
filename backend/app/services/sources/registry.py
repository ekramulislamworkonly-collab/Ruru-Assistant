from fastapi import status

from app.core.exceptions import AppException
from app.services.sources.base import AdapterMetadata, BaseSourceAdapter
from app.services.sources.company_career_page import CompanyCareerPageAdapter
from app.services.sources.job_website import JobWebsiteAdapter
from app.services.sources.other import OtherSourceAdapter
from app.services.sources.rss_feed import RssFeedAdapter
from app.services.sources.telegram import TelegramAdapter


class SourceAdapterRegistry:
    """Registry mapping source_type identifiers to pluggable BaseSourceAdapter instances."""

    def __init__(self) -> None:
        self._adapters: dict[str, BaseSourceAdapter] = {}

    def register(self, adapter: BaseSourceAdapter) -> None:
        self._adapters[adapter.metadata.source_type] = adapter

    def get(self, source_type: str) -> BaseSourceAdapter:
        adapter = self._adapters.get(source_type)
        if adapter is None:
            raise AppException(
                message=f"Unsupported job source type '{source_type}'.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="unsupported_source_type",
            )
        return adapter

    def list_metadata(self) -> list[AdapterMetadata]:
        return [adapter.metadata for adapter in self._adapters.values()]


registry = SourceAdapterRegistry()
registry.register(JobWebsiteAdapter())
registry.register(CompanyCareerPageAdapter())
registry.register(TelegramAdapter())
registry.register(RssFeedAdapter())
registry.register(OtherSourceAdapter())


def get_source_adapter(source_type: str) -> BaseSourceAdapter:
    """Return the registered adapter for a given source_type."""
    return registry.get(source_type)


def list_source_adapters() -> list[AdapterMetadata]:
    """Return metadata for all registered job source adapters."""
    return registry.list_metadata()
