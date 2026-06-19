from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.config import Settings, get_settings
from app.core.http import RetryingHttpClient
from app.dependencies import (
    build_twitter_service_for_provider,
    get_http_client,
    get_raw_payload_repository,
    get_twitter_service,
)
from app.repositories.raw_payloads import RawPayloadRepository
from app.schemas.accounts import AccountSearchResponse, AccountsResponse
from app.schemas.posts import (
    AccountPostsByHandlesRequest,
    AccountPostsByHandlesResponse,
    AccountPostsPage,
    PostsPageResponse,
)
from app.services.twitter_collection import TwitterCollectionService

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("/default", response_model=AccountsResponse)
async def get_default_accounts(
    settings: Annotated[Settings, Depends(get_settings)],
    service: Annotated[TwitterCollectionService, Depends(get_twitter_service)],
    include_raw: bool = Query(default=False),
) -> AccountsResponse:
    accounts = await service.get_default_accounts(
        settings.default_twitter_handles,
        include_raw=include_raw,
    )
    return AccountsResponse(accounts=accounts)


@router.get("/search", response_model=AccountSearchResponse)
async def search_accounts(
    service: Annotated[TwitterCollectionService, Depends(get_twitter_service)],
    query: str = Query(..., min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
    include_raw: bool = Query(default=False),
) -> AccountSearchResponse:
    page = await service.search_accounts(
        query,
        limit=limit,
        cursor=cursor,
        include_raw=include_raw,
    )
    return AccountSearchResponse(
        accounts=page.items,
        next_cursor=page.next_cursor,
        has_next_page=page.has_next_page,
    )


@router.post("/posts/by-handles", response_model=AccountPostsByHandlesResponse)
async def get_accounts_posts(
    payload: AccountPostsByHandlesRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    http_client: Annotated[RetryingHttpClient, Depends(get_http_client)],
    raw_payloads: Annotated[RawPayloadRepository, Depends(get_raw_payload_repository)],
) -> AccountPostsByHandlesResponse:
    service = build_twitter_service_for_provider(
        payload.provider_key,
        settings=settings,
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    pages = await service.get_accounts_posts(
        payload.handles,
        limit=payload.limit,
        with_replies=payload.with_replies,
        include_raw=payload.include_raw,
    )
    return AccountPostsByHandlesResponse(
        accounts=[
            AccountPostsPage(
                handle=handle,
                posts=page.items,
                next_cursor=page.next_cursor,
                has_next_page=page.has_next_page,
            )
            for handle, page in pages.items()
        ]
    )


@router.get("/{handle}/posts", response_model=PostsPageResponse)
async def get_account_posts(
    service: Annotated[TwitterCollectionService, Depends(get_twitter_service)],
    handle: str,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
    with_replies: bool = Query(default=False),
    include_raw: bool = Query(default=False),
) -> PostsPageResponse:
    page = await service.get_account_posts(
        handle,
        limit=limit,
        cursor=cursor,
        with_replies=with_replies,
        include_raw=include_raw,
    )
    return PostsPageResponse(
        posts=page.items,
        next_cursor=page.next_cursor,
        has_next_page=page.has_next_page,
    )
