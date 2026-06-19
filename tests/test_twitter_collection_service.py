from datetime import date

from app.schemas.common import Page
from app.schemas.posts import Post
from app.services.twitter_collection import TwitterCollectionService


class FakeProvider:
    provider_key = "fake"

    def __init__(self) -> None:
        self.handles: list[str] = []

    async def get_accounts(self, handles: list[str], *, include_raw: bool = False):
        raise NotImplementedError

    async def search_accounts(
        self,
        query: str,
        *,
        limit: int,
        cursor: str | None = None,
        include_raw: bool = False,
    ):
        raise NotImplementedError

    async def get_account_posts(
        self,
        handle: str,
        *,
        limit: int,
        cursor: str | None = None,
        with_replies: bool = False,
        include_raw: bool = False,
    ) -> Page[Post]:
        self.handles.append(handle)
        return Page(
            items=[Post(id=f"{handle}-post")],
            next_cursor=f"{handle}-next",
            has_next_page=True,
        )

    async def get_posts_by_ids(self, ids: list[str], *, include_raw: bool = False):
        raise NotImplementedError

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
    ):
        raise NotImplementedError

    async def get_replies(
        self,
        post_id: str,
        *,
        limit: int,
        cursor: str | None = None,
        include_raw: bool = False,
    ):
        raise NotImplementedError


async def test_get_accounts_posts_cleans_and_collects_each_handle() -> None:
    provider = FakeProvider()
    service = TwitterCollectionService(provider)

    pages = await service.get_accounts_posts(["@OpenAI", "elonmusk"], limit=1)

    assert provider.handles == ["OpenAI", "elonmusk"]
    assert pages["OpenAI"].items[0].id == "OpenAI-post"
    assert pages["elonmusk"].next_cursor == "elonmusk-next"
