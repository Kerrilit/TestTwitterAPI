from app.providers.base import XProvider
from app.schemas.accounts import Account
from app.schemas.common import Page
from app.schemas.posts import Post, Reply
from app.utils.twitter import clean_handle, extract_post_id


class TwitterCollectionService:
    def __init__(self, provider: XProvider) -> None:
        self._provider = provider

    async def get_default_accounts(
        self,
        handles: list[str],
        *,
        include_raw: bool = False,
    ) -> list[Account]:
        return await self._provider.get_accounts(
            [clean_handle(handle) for handle in handles],
            include_raw=include_raw,
        )

    async def search_accounts(
        self,
        query: str,
        *,
        limit: int,
        cursor: str | None = None,
        include_raw: bool = False,
    ) -> Page[Account]:
        return await self._provider.search_accounts(
            query,
            limit=limit,
            cursor=cursor,
            include_raw=include_raw,
        )

    async def get_account_posts(
        self,
        handle: str,
        *,
        limit: int,
        cursor: str | None = None,
        with_replies: bool = False,
        replies_limit: int = 10,
        include_raw: bool = False,
    ) -> Page[Post]:
        return await self._provider.get_account_posts(
            clean_handle(handle),
            limit=limit,
            cursor=cursor,
            with_replies=with_replies,
            replies_limit=replies_limit,
            include_raw=include_raw,
        )

    async def get_posts_by_ids(self, ids: list[str], *, include_raw: bool = False) -> list[Post]:
        return await self._provider.get_posts_by_ids(
            [extract_post_id(item) for item in ids],
            include_raw=include_raw,
        )

    async def search_posts(
        self,
        query: str,
        *,
        limit: int,
        cursor: str | None = None,
        query_type: str = "Latest",
        include_raw: bool = False,
    ) -> Page[Post]:
        return await self._provider.search_posts(
            query,
            limit=limit,
            cursor=cursor,
            query_type=query_type,
            include_raw=include_raw,
        )

    async def get_replies(
        self,
        post_id: str,
        *,
        limit: int,
        cursor: str | None = None,
        include_raw: bool = False,
    ) -> Page[Reply]:
        return await self._provider.get_replies(
            extract_post_id(post_id),
            limit=limit,
            cursor=cursor,
            include_raw=include_raw,
        )
