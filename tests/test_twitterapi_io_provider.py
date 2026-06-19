import asyncio
from datetime import date
from pathlib import Path

import pytest
from httpx import MockTransport, Request, Response

from app.core.config import Settings
from app.core.http import RetryingHttpClient
from app.providers.twitterapi_io import TwitterApiIoConfig, TwitterApiIoProvider
from app.repositories.raw_payloads import FileRawPayloadRepository, RawPayloadRepository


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
    return FileRawPayloadRepository(tmp_path, enabled=True)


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
        config=TwitterApiIoConfig(
            api_key=settings.twitterapi_io_api_key,
            base_url=settings.twitterapi_io_base_url,
        ),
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
async def test_get_accounts_fetches_handles_in_parallel(
    settings: Settings,
    raw_payloads: RawPayloadRepository,
) -> None:
    in_flight = 0
    max_in_flight = 0

    async def handler(request: Request) -> Response:
        nonlocal in_flight, max_in_flight
        in_flight += 1
        max_in_flight = max(max_in_flight, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1
        return Response(
            200,
            json={
                "id": request.url.params["userName"],
                "userName": request.url.params["userName"],
            },
        )

    parallel_settings = settings.model_copy(
        update={
            "provider_max_requests_per_second": 0,
            "provider_max_requests_per_minute": 0,
        }
    )
    http_client = RetryingHttpClient(parallel_settings, transport=MockTransport(handler))
    provider = TwitterApiIoProvider(
        config=TwitterApiIoConfig(
            api_key=settings.twitterapi_io_api_key,
            base_url=settings.twitterapi_io_base_url,
        ),
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    try:
        accounts = await provider.get_accounts(["OpenAI", "elonmusk"])

        assert [account.username for account in accounts] == ["OpenAI", "elonmusk"]
        assert max_in_flight == 2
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
        config=TwitterApiIoConfig(
            api_key=settings.twitterapi_io_api_key,
            base_url=settings.twitterapi_io_base_url,
        ),
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    try:
        page = await provider.search_posts("AI", limit=20)

        assert page.items[0].id == "123"
        assert page.items[0].metrics.likes == 5
        assert page.has_next_page is True
        assert page.next_cursor is not None
    finally:
        await http_client.close()


@pytest.mark.asyncio
async def test_search_posts_normalizes_media_with_pydantic_aliases(
    settings: Settings,
    raw_payloads: RawPayloadRepository,
) -> None:
    def handler(request: Request) -> Response:
        return Response(
            200,
            json={
                "tweets": [
                    {
                        "id": "123",
                        "text": "hello",
                        "media": [
                            {
                                "type": "photo",
                                "media_url_https": "https://example.test/photo.jpg",
                                "thumbnailUrl": "https://example.test/thumb.jpg",
                            }
                        ],
                    },
                    {
                        "id": "456",
                        "text": "video",
                        "extendedEntities": {
                            "media": [
                                {
                                    "type": "video",
                                    "mediaUrl": "https://example.test/video.mp4",
                                    "preview_image_url": "https://example.test/preview.jpg",
                                    "durationMs": "1234",
                                }
                            ]
                        },
                    },
                ],
                "has_next_page": False,
                "next_cursor": None,
            },
        )

    http_client = RetryingHttpClient(settings, transport=MockTransport(handler))
    provider = TwitterApiIoProvider(
        config=TwitterApiIoConfig(
            api_key=settings.twitterapi_io_api_key,
            base_url=settings.twitterapi_io_base_url,
        ),
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    try:
        page = await provider.search_posts("AI", limit=20)

        assert page.items[0].media[0].url == "https://example.test/photo.jpg"
        assert page.items[0].media[0].preview_url == "https://example.test/thumb.jpg"
        assert page.items[1].media[0].url == "https://example.test/video.mp4"
        assert page.items[1].media[0].duration_ms == 1234
    finally:
        await http_client.close()


@pytest.mark.asyncio
async def test_get_account_posts_passes_include_replies_flag(
    settings: Settings,
    raw_payloads: RawPayloadRepository,
) -> None:
    def handler(request: Request) -> Response:
        assert request.url.path == "/twitter/user/last_tweets"
        assert request.url.params["userName"] == "OpenAI"
        assert request.url.params["includeReplies"] == "true"
        return Response(
            200,
            json={
                "tweets": [
                    {
                        "id": "123",
                        "text": "hello",
                        "author": {"userName": "OpenAI", "name": "OpenAI"},
                    }
                ],
                "has_next_page": False,
                "next_cursor": None,
            },
        )

    http_client = RetryingHttpClient(settings, transport=MockTransport(handler))
    provider = TwitterApiIoProvider(
        config=TwitterApiIoConfig(
            api_key=settings.twitterapi_io_api_key,
            base_url=settings.twitterapi_io_base_url,
        ),
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    try:
        page = await provider.get_account_posts("OpenAI", limit=20, with_replies=True)

        assert page.items[0].id == "123"
    finally:
        await http_client.close()


@pytest.mark.asyncio
async def test_search_posts_cursor_keeps_remaining_items_from_provider_page(
    settings: Settings,
    raw_payloads: RawPayloadRepository,
) -> None:
    calls = 0

    def handler(request: Request) -> Response:
        nonlocal calls
        calls += 1
        assert "cursor" not in request.url.params
        return Response(
            200,
            json={
                "tweets": [
                    {"id": "1", "text": "first"},
                    {"id": "2", "text": "second"},
                    {"id": "3", "text": "third"},
                ],
                "has_next_page": True,
                "next_cursor": "provider-next",
            },
        )

    http_client = RetryingHttpClient(settings, transport=MockTransport(handler))
    provider = TwitterApiIoProvider(
        config=TwitterApiIoConfig(
            api_key=settings.twitterapi_io_api_key,
            base_url=settings.twitterapi_io_base_url,
        ),
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    try:
        first_page = await provider.search_posts("AI", limit=1)
        second_page = await provider.search_posts("AI", limit=1, cursor=first_page.next_cursor)

        assert first_page.items[0].id == "1"
        assert second_page.items[0].id == "2"
        assert calls == 2
    finally:
        await http_client.close()


@pytest.mark.asyncio
async def test_search_posts_appends_date_filters_to_query(
    settings: Settings,
    raw_payloads: RawPayloadRepository,
) -> None:
    def handler(request: Request) -> Response:
        assert request.url.path == "/twitter/tweet/advanced_search"
        assert (
            request.url.params["query"] == "from:OpenAI since_time:1780272000 until_time:1780444800"
        )
        return Response(200, json={"tweets": [], "has_next_page": False, "next_cursor": None})

    http_client = RetryingHttpClient(settings, transport=MockTransport(handler))
    provider = TwitterApiIoProvider(
        config=TwitterApiIoConfig(
            api_key=settings.twitterapi_io_api_key,
            base_url=settings.twitterapi_io_base_url,
        ),
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    try:
        page = await provider.search_posts(
            "from:OpenAI",
            limit=20,
            since_date=date(2026, 6, 1),
            until_date=date(2026, 6, 2),
        )

        assert page.items == []
    finally:
        await http_client.close()
