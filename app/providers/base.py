from abc import ABC, abstractmethod
from datetime import date

from app.schemas.accounts import Account
from app.schemas.common import Page
from app.schemas.posts import Post, Reply


class XProvider(ABC):
    provider_key: str

    @abstractmethod
    async def get_accounts(self, handles: list[str], *, include_raw: bool = False) -> list[Account]:
        raise NotImplementedError

    @abstractmethod
    async def search_accounts(
        self,
        query: str,
        *,
        limit: int,
        cursor: str | None = None,
        include_raw: bool = False,
    ) -> Page[Account]:
        raise NotImplementedError

    @abstractmethod
    async def get_account_posts(
        self,
        handle: str,
        *,
        limit: int,
        cursor: str | None = None,
        with_replies: bool = False,
        include_raw: bool = False,
    ) -> Page[Post]:
        raise NotImplementedError

    @abstractmethod
    async def get_posts_by_ids(
        self,
        ids: list[str],
        *,
        include_raw: bool = False,
    ) -> list[Post]:
        raise NotImplementedError

    @abstractmethod
    async def search_posts(
        self,
        query: str,
        *,
        limit: int,
        cursor: str | None = None,
        query_type: str = "Latest",
        since_date: date | None = None,
        until_date: date | None = None,
        include_raw: bool = False,
    ) -> Page[Post]:
        raise NotImplementedError

    @abstractmethod
    async def get_replies(
        self,
        post_id: str,
        *,
        limit: int,
        cursor: str | None = None,
        include_raw: bool = False,
    ) -> Page[Reply]:
        raise NotImplementedError
