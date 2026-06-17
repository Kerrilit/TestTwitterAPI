from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.config import Settings, get_settings
from app.dependencies import get_twitter_service
from app.schemas.accounts import AccountSearchResponse, AccountsResponse
from app.schemas.posts import PostsPageResponse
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


@router.get("/{handle}/posts", response_model=PostsPageResponse)
async def get_account_posts(
    service: Annotated[TwitterCollectionService, Depends(get_twitter_service)],
    handle: str,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
    with_replies: bool = Query(default=False),
    replies_limit: int = Query(default=10, ge=1, le=100),
    include_raw: bool = Query(default=False),
) -> PostsPageResponse:
    page = await service.get_account_posts(
        handle,
        limit=limit,
        cursor=cursor,
        with_replies=with_replies,
        replies_limit=replies_limit,
        include_raw=include_raw,
    )
    return PostsPageResponse(
        posts=page.items,
        next_cursor=page.next_cursor,
        has_next_page=page.has_next_page,
    )
