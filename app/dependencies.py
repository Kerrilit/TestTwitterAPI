from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.core.http import RetryingHttpClient
from app.providers.factory import build_provider
from app.repositories.raw_payloads import FileRawPayloadRepository, RawPayloadRepository
from app.services.twitter_collection import TwitterCollectionService


def get_http_client(request: Request) -> RetryingHttpClient:
    return request.app.state.http_client


def get_raw_payload_repository(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RawPayloadRepository:
    return FileRawPayloadRepository(
        base_dir=settings.raw_payload_log_dir,
        enabled=settings.raw_payload_log_enabled,
    )


def build_twitter_service_for_provider(
    provider_key: str | None,
    *,
    settings: Settings,
    http_client: RetryingHttpClient,
    raw_payloads: RawPayloadRepository,
) -> TwitterCollectionService:
    provider = build_provider(
        provider_key or settings.twitter_provider_key,
        settings=settings,
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    return TwitterCollectionService(provider)


def get_twitter_service(
    settings: Annotated[Settings, Depends(get_settings)],
    http_client: Annotated[RetryingHttpClient, Depends(get_http_client)],
    raw_payloads: Annotated[RawPayloadRepository, Depends(get_raw_payload_repository)],
    provider_key: str | None = None,
) -> TwitterCollectionService:
    return build_twitter_service_for_provider(
        provider_key,
        settings=settings,
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
