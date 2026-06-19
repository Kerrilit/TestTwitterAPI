from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import Settings, get_settings
from app.core.http import RetryingHttpClient
from app.dependencies import (
    build_twitter_service_for_provider,
    get_http_client,
    get_raw_payload_repository,
    get_twitter_service,
)
from app.repositories.raw_payloads import RawPayloadRepository
from app.schemas.posts import (
    PostsByIdsRequest,
    PostsByIdsResponse,
    PostsPageResponse,
    RepliesPageResponse,
)
from app.services.twitter_collection import TwitterCollectionService

router = APIRouter(prefix="/posts", tags=["posts"])
SINCE_DATE_QUERY = Query(default=None)
UNTIL_DATE_QUERY = Query(default=None)


@router.post("/by-ids", response_model=PostsByIdsResponse)
async def get_posts_by_ids(
    payload: PostsByIdsRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    http_client: Annotated[RetryingHttpClient, Depends(get_http_client)],
    raw_payloads: Annotated[RawPayloadRepository, Depends(get_raw_payload_repository)],
) -> PostsByIdsResponse:
    service = build_twitter_service_for_provider(
        payload.provider_key,
        settings=settings,
        http_client=http_client,
        raw_payloads=raw_payloads,
    )
    posts = await service.get_posts_by_ids(payload.ids, include_raw=payload.include_raw)
    return PostsByIdsResponse(posts=posts)


@router.get("/search", response_model=PostsPageResponse)
async def search_posts(
    service: Annotated[TwitterCollectionService, Depends(get_twitter_service)],
    query: str = Query(..., min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
    query_type: str = Query(default="Latest", pattern="^(Latest|Top)$"),
    since_date: date | None = SINCE_DATE_QUERY,
    until_date: date | None = UNTIL_DATE_QUERY,
    include_raw: bool = Query(default=False),
) -> PostsPageResponse:
    if since_date and until_date and since_date > until_date:
        raise HTTPException(
            status_code=422,
            detail="since_date must be less than or equal to until_date.",
        )
    page = await service.search_posts(
        query,
        limit=limit,
        cursor=cursor,
        query_type=query_type,
        since_date=since_date,
        until_date=until_date,
        include_raw=include_raw,
    )
    return PostsPageResponse(
        posts=page.items,
        next_cursor=page.next_cursor,
        has_next_page=page.has_next_page,
    )


@router.get("/{post_id}/replies", response_model=RepliesPageResponse)
async def get_post_replies(
    service: Annotated[TwitterCollectionService, Depends(get_twitter_service)],
    post_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
    include_raw: bool = Query(default=False),
) -> RepliesPageResponse:
    page = await service.get_replies(
        post_id,
        limit=limit,
        cursor=cursor,
        include_raw=include_raw,
    )
    return RepliesPageResponse(
        replies=page.items,
        next_cursor=page.next_cursor,
        has_next_page=page.has_next_page,
    )
