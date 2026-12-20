from pathlib import Path

import pytest
from httpx import MockTransport, Request, Response

from app.core.config import Settings
from app.core.errors import ProviderBadResponseError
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


@pytest.mark.asyncio
async def test_account_search_on_configured_base(
    settings: Settings, raw_payloads: RawPayloadRepository
) -> None:
    settings.twitterapi_io_base_url = "https://read.example/v1/"
    settings.twitterapi_io_api_key = "separate-key"

    def handler(request: Request) -> Response:
        assert request.url.host == "read.example"
        assert request.url.path == "/v1/twitter/user/search"
        assert request.headers["x-api-key"] == "separate-key"
        assert request.url.params["cursor"] == "a+/="
        return Response(200, json={
            "users": [
                {"screen_name": "alice", "followers_count": 0, "friends_count": 2,
                 "statuses_count": 3, "profile_image_url_https": "https://img.example/a"},
                {"userName": "bob", "followers": 0, "following": 0, "statusesCount": 0},
            ],
            "has_next_page": True,
            "next_cursor": "next",
        })

    client = RetryingHttpClient(settings, transport=MockTransport(handler))
    provider = TwitterApiIoProvider(settings=settings, http_client=client, raw_payloads=raw_payloads)
    try:
        page = await provider.search_accounts("example", limit=2, cursor="a+/=")
    finally:
        await client.close()

    alice, bob = page.items
    assert (alice.followers_count, alice.following_count, alice.posts_count) == (0, 2, 3)
    assert alice.avatar_url == "https://img.example/a"
    assert (bob.followers_count, bob.following_count, bob.posts_count) == (0, 0, 0)
    assert page.has_next_page and page.next_cursor == "next"


@pytest.mark.asyncio
async def test_retired_endpoint_is_terminal(
    settings: Settings, raw_payloads: RawPayloadRepository
) -> None:
    calls = 0

    def handler(request: Request) -> Response:
        nonlocal calls
        calls += 1
        return Response(410, json={"code": "service_discontinued"})

    client = RetryingHttpClient(settings, transport=MockTransport(handler))
    provider = TwitterApiIoProvider(settings=settings, http_client=client, raw_payloads=raw_payloads)
    try:
        with pytest.raises(ProviderBadResponseError, match="410") as error:
            await provider.get_accounts(["alice"])
    finally:
        await client.close()
    assert calls == 1
    assert error.value.details["status_code"] == 410
    assert "body" not in error.value.details
