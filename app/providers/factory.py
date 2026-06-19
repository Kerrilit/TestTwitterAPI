from app.core.config import Settings
from app.core.errors import UnsupportedProviderError
from app.core.http import RetryingHttpClient
from app.providers.base import XProvider
from app.providers.twitterapi_io import TwitterApiIoConfig, TwitterApiIoProvider
from app.repositories.raw_payloads import RawPayloadRepository


def build_provider(
    provider_key: str,
    *,
    settings: Settings,
    http_client: RetryingHttpClient,
    raw_payloads: RawPayloadRepository,
) -> XProvider:
    if provider_key == TwitterApiIoProvider.provider_key:
        return TwitterApiIoProvider(
            config=TwitterApiIoConfig(
                api_key=settings.twitterapi_io_api_key,
                base_url=settings.twitterapi_io_base_url,
            ),
            http_client=http_client,
            raw_payloads=raw_payloads,
        )
    raise UnsupportedProviderError(
        f"Unsupported provider_key: {provider_key}",
        details={"provider_key": provider_key},
    )
