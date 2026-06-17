from pathlib import Path

import pytest
from httpx import MockTransport, Request, Response

from app.core.config import Settings
from app.core.http import RetryingHttpClient
from app.providers.twitterapi_io import TwitterApiIoProvider
from app.repositories.raw_payloads import RawPayloadRepository


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        twitterapi_io_api_key="test-key",
        twitterapi_io_base_url="https://api.twitterapi.io",
        http_max_retries=1,
        http_backoff_base_seconds=0,
        http_backoff_max_seconds=0,
        raw_payload_log_dir=tmp_path,
    )


@pytest.fixture
def raw_payloads(tmp_path: Path) -> RawPayloadRepository:
    return RawPayloadRepository(tmp_path, enabled=True)


@pytest.mark.asyncio
async def test_get_accounts_normalizes_response(
    settings: Settings,
    raw_payloads: RawPayloadRepository,
) -> None:
    def handler(request: Request) -> Response:
        assert request.url.path == "/twitter/user/info"
        assert request.url.params["userName"] == "elonmusk"
        return Response(
            200,
            json={
                "id": "1",
                "userName": "elonmusk",
                "name": "Elon Musk",
                "followers": 100,
                "statusesCount": 42,
            },
        )

    http_client = RetryingHttpClient(settings, transport=MockTransport(handler))
    provider = TwitterApiIoProvider(
        settings=settings,
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    try:
        accounts = await provider.get_accounts(["elonmusk"])

        assert accounts[0].username == "elonmusk"
        assert accounts[0].display_name == "Elon Musk"
        assert accounts[0].followers_count == 100
        assert accounts[0].provider_metadata is not None
        assert accounts[0].provider_metadata.raw_payload_ref is not None
    finally:
        await http_client.close()


@pytest.mark.asyncio
async def test_search_posts_returns_cursor(
    settings: Settings,
    raw_payloads: RawPayloadRepository,
) -> None:
    def handler(request: Request) -> Response:
        assert request.url.path == "/twitter/tweet/advanced_search"
        assert request.url.params["query"] == "AI"
        return Response(
            200,
            json={
                "tweets": [
                    {
                        "id": "123",
                        "text": "hello",
                        "author": {"userName": "openai", "name": "OpenAI"},
                        "likeCount": 5,
                    }
                ],
                "has_next_page": True,
                "next_cursor": "next",
            },
        )

    http_client = RetryingHttpClient(settings, transport=MockTransport(handler))
    provider = TwitterApiIoProvider(
        settings=settings,
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    try:
        page = await provider.search_posts("AI", limit=20)

        assert page.items[0].id == "123"
        assert page.items[0].metrics.likes == 5
        assert page.has_next_page is True
        assert page.next_cursor == "next"
    finally:
        await http_client.close()
