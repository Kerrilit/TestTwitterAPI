import pytest
from httpx import MockTransport, Request, Response

from app.core.config import Settings
from app.core.errors import ProviderRateLimitError
from app.core.http import RetryingHttpClient


@pytest.mark.asyncio
async def test_http_client_retries_retryable_status() -> None:
    settings = Settings(
        twitterapi_io_api_key="test-key",
        http_max_retries=1,
        http_backoff_base_seconds=0,
        http_backoff_max_seconds=0,
    )
    calls = 0

    def handler(request: Request) -> Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return Response(500)
        return Response(200, json={"ok": True})

    client = RetryingHttpClient(settings, transport=MockTransport(handler))
    try:
        response = await client.request("GET", "https://example.test/retry", provider_key="test")

        assert response.status_code == 200
        assert calls == 2
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_http_client_raises_rate_limit_after_retries() -> None:
    settings = Settings(
        twitterapi_io_api_key="test-key",
        http_max_retries=0,
        http_backoff_base_seconds=0,
        http_backoff_max_seconds=0,
    )
    def handler(request: Request) -> Response:
        return Response(429)

    client = RetryingHttpClient(settings, transport=MockTransport(handler))
    try:
        with pytest.raises(ProviderRateLimitError):
            await client.request("GET", "https://example.test/rate-limit", provider_key="test")
    finally:
        await client.close()
