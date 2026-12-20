from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings
from app.core.errors import ProviderBadResponseError, ProviderNotConfiguredError
from app.core.http import RetryingHttpClient
from app.repositories.raw_payloads import RawPayloadRepository
from app.schemas.accounts import Account
from app.schemas.common import Page, ProviderMetadata
from app.schemas.posts import MediaItem, Post, Reply
from app.utils.twitter import (
    canonical_post_url,
    canonical_profile_url,
    clean_handle,
    extract_post_id,
)


class TwitterApiIoProvider:
    provider_key = "twitterapi_io"

    def __init__(
        self,
        *,
        settings: Settings,
        http_client: RetryingHttpClient,
        raw_payloads: RawPayloadRepository,
    ) -> None:
        if not settings.twitterapi_io_api_key:
            raise ProviderNotConfiguredError(
                "TWITTERAPI_IO_API_KEY is required for twitterapi_io provider."
            )
        self._settings = settings
        self._http_client = http_client
        self._raw_payloads = raw_payloads
        self._base_url = settings.twitterapi_io_base_url.rstrip("/")

    async def get_accounts(self, handles: list[str], *, include_raw: bool = False) -> list[Account]:
        accounts: list[Account] = []
        for handle in handles:
            payload, raw_ref = await self._get_json(
                "get_account",
                "/twitter/user/info",
                params={"userName": clean_handle(handle)},
            )
            account = self._normalize_account(payload, raw_ref=raw_ref, include_raw=include_raw)
            accounts.append(account)
        return accounts

    async def search_accounts(
        self,
        query: str,
        *,
        limit: int,
        cursor: str | None = None,
        include_raw: bool = False,
    ) -> Page[Account]:
        params: dict[str, Any] = {"query": query}
        if cursor:
            params["cursor"] = cursor
        payload, raw_ref = await self._get_json(
            "search_accounts",
            "/twitter/user/search",
            params=params,
        )
        users = self._extract_list(payload, "users", "data")
        accounts = [
            self._normalize_account(item, raw_ref=raw_ref, include_raw=include_raw)
            for item in users[:limit]
        ]
        return Page(
            items=accounts,
            next_cursor=payload.get("next_cursor") or payload.get("nextCursor"),
            has_next_page=bool(payload.get("has_next_page") or payload.get("hasNextPage")),
            provider_metadata=self._metadata(raw_ref, raw=payload if include_raw else None),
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
        params: dict[str, Any] = {"userName": clean_handle(handle)}
        if cursor:
            params["cursor"] = cursor
        payload, raw_ref = await self._get_json(
            "get_account_posts",
            "/twitter/user/last_tweets",
            params=params,
        )
        tweets = self._extract_list(payload, "tweets", "data")
        posts = [
            self._normalize_post(item, raw_ref=raw_ref, include_raw=include_raw)
            for item in tweets[:limit]
        ]
        if with_replies:
            for post in posts:
                replies_page = await self.get_replies(
                    post.id,
                    limit=replies_limit,
                    include_raw=include_raw,
                )
                post.replies = replies_page.items

        return Page(
            items=posts,
            next_cursor=payload.get("next_cursor") or payload.get("nextCursor"),
            has_next_page=bool(payload.get("has_next_page") or payload.get("hasNextPage")),
            provider_metadata=self._metadata(raw_ref, raw=payload if include_raw else None),
        )

    async def get_posts_by_ids(
        self,
        ids: list[str],
        *,
        include_raw: bool = False,
    ) -> list[Post]:
        clean_ids = [extract_post_id(item) for item in ids]
        payload, raw_ref = await self._get_json(
            "get_posts_by_ids",
            "/twitter/tweets",
            params={"tweet_ids": ",".join(clean_ids)},
        )
        tweets = self._extract_list(payload, "tweets", "data")
        if isinstance(payload, list):
            tweets = payload
        return [
            self._normalize_post(item, raw_ref=raw_ref, include_raw=include_raw)
            for item in tweets
        ]

    async def search_posts(
        self,
        query: str,
        *,
        limit: int,
        cursor: str | None = None,
        query_type: str = "Latest",
        include_raw: bool = False,
    ) -> Page[Post]:
        params: dict[str, Any] = {"query": query, "queryType": query_type}
        if cursor:
            params["cursor"] = cursor
        payload, raw_ref = await self._get_json(
            "search_posts",
            "/twitter/tweet/advanced_search",
            params=params,
        )
        tweets = self._extract_list(payload, "tweets", "data")
        posts = [
            self._normalize_post(item, raw_ref=raw_ref, include_raw=include_raw)
            for item in tweets[:limit]
        ]
        return Page(
            items=posts,
            next_cursor=payload.get("next_cursor") or payload.get("nextCursor"),
            has_next_page=bool(payload.get("has_next_page") or payload.get("hasNextPage")),
            provider_metadata=self._metadata(raw_ref, raw=payload if include_raw else None),
        )

    async def get_replies(
        self,
        post_id: str,
        *,
        limit: int,
        cursor: str | None = None,
        include_raw: bool = False,
    ) -> Page[Reply]:
        params: dict[str, Any] = {"tweetId": extract_post_id(post_id)}
        if cursor:
            params["cursor"] = cursor
        payload, raw_ref = await self._get_json(
            "get_replies",
            "/twitter/tweet/replies",
            params=params,
        )
        tweets = self._extract_list(payload, "tweets", "replies", "data")
        replies = [
            self._normalize_reply(
                item,
                parent_post_id=extract_post_id(post_id),
                raw_ref=raw_ref,
                include_raw=include_raw,
            )
            for item in tweets[:limit]
        ]
        return Page(
            items=replies,
            next_cursor=payload.get("next_cursor") or payload.get("nextCursor"),
            has_next_page=bool(payload.get("has_next_page") or payload.get("hasNextPage")),
            provider_metadata=self._metadata(raw_ref, raw=payload if include_raw else None),
        )

    async def _get_json(
        self,
        operation: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | list[Any], str | None]:
        url = f"{self._base_url}{path}"
        response = await self._http_client.request(
            "GET",
            url,
            provider_key=self.provider_key,
            headers={"X-API-Key": self._settings.twitterapi_io_api_key},
            params=params,
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderBadResponseError(
                "Provider returned non-JSON response.",
                details={"provider_key": self.provider_key, "url": url},
            ) from exc

        if isinstance(payload, dict) and payload.get("status") == "error":
            raise ProviderBadResponseError(
                payload.get("msg") or "Provider returned an error.",
                details={"provider_key": self.provider_key, "operation": operation},
            )

        raw_ref = self._raw_payloads.save(
            provider_key=self.provider_key,
            operation=operation,
            request={"path": path, "params": params or {}},
            payload=payload,
        )
        return payload, raw_ref

    def _normalize_account(
        self,
        payload: dict[str, Any],
        *,
        raw_ref: str | None,
        include_raw: bool,
    ) -> Account:
        user = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        username = (
            user.get("userName")
            or user.get("username")
            or user.get("screen_name")
            or user.get("screenName")
            or ""
        )

        def count(*fields: str) -> int | None:
            for field in fields:
                value = self._as_int(user.get(field))
                if value is not None:
                    return value
            return None

        return Account(
            id=self._as_str(user.get("id") or user.get("rest_id")),
            username=username,
            display_name=user.get("name") or user.get("displayName"),
            description=user.get("description") or user.get("bio"),
            url=user.get("url") or canonical_profile_url(username),
            followers_count=count("followers", "followersCount", "followers_count"),
            following_count=count("following", "followingCount", "following_count", "friends_count"),
            posts_count=count("statusesCount", "tweetCount", "postsCount", "statuses_count"),
            avatar_url=(
                user.get("profilePicture")
                or user.get("profile_image_url_https")
                or user.get("profile_image_url")
                or user.get("avatar")
                or user.get("profileImageUrl")
            ),
            location=user.get("location"),
            verified=self._as_bool(user.get("isBlueVerified") or user.get("verified")),
            created_at=user.get("createdAt") or user.get("created_at"),
            provider_metadata=self._metadata(raw_ref, raw=payload if include_raw else None),
        )

    def _normalize_post(
        self,
        payload: dict[str, Any],
        *,
        raw_ref: str | None,
        include_raw: bool,
    ) -> Post:
        author_payload = payload.get("author") if isinstance(payload.get("author"), dict) else None
        author = (
            self._normalize_account(author_payload, raw_ref=raw_ref, include_raw=False)
            if author_payload
            else None
        )
        post_id = (
            self._as_str(payload.get("id") or payload.get("tweetId") or payload.get("rest_id"))
            or ""
        )
        username = author.username if author else None
        return Post(
            id=post_id,
            url=payload.get("url") or canonical_post_url(username, post_id),
            text=payload.get("text") or payload.get("full_text"),
            created_at=payload.get("createdAt") or payload.get("created_at"),
            lang=payload.get("lang"),
            author=author,
            metrics={
                "retweets": self._as_int(payload.get("retweetCount")),
                "replies": self._as_int(payload.get("replyCount")),
                "likes": self._as_int(payload.get("likeCount")),
                "quotes": self._as_int(payload.get("quoteCount")),
                "views": self._as_int(payload.get("viewCount")),
                "bookmarks": self._as_int(payload.get("bookmarkCount")),
            },
            media=self._normalize_media(payload),
            is_reply=self._as_bool(payload.get("isReply")),
            in_reply_to_id=self._as_str(payload.get("inReplyToId")),
            conversation_id=self._as_str(
                payload.get("conversationId") or payload.get("conversation_id")
            ),
            provider_metadata=self._metadata(raw_ref, raw=payload if include_raw else None),
        )

    def _normalize_reply(
        self,
        payload: dict[str, Any],
        *,
        parent_post_id: str,
        raw_ref: str | None,
        include_raw: bool,
    ) -> Reply:
        post = self._normalize_post(payload, raw_ref=raw_ref, include_raw=include_raw)
        return Reply(**post.model_dump(), parent_post_id=parent_post_id)

    def _normalize_media(self, payload: dict[str, Any]) -> list[MediaItem]:
        media_payload = payload.get("media") or payload.get("extendedEntities") or []
        if isinstance(media_payload, dict):
            media_payload = media_payload.get("media") or media_payload.get("items") or []
        if not isinstance(media_payload, list):
            return []
        return [
            MediaItem(
                type=item.get("type") if isinstance(item, dict) else None,
                url=(
                    item.get("url")
                    or item.get("media_url_https")
                    or item.get("mediaUrl")
                    if isinstance(item, dict)
                    else None
                ),
                preview_url=(
                    item.get("preview_image_url")
                    or item.get("thumbnailUrl")
                    if isinstance(item, dict)
                    else None
                ),
                duration_ms=self._as_int(item.get("duration_millis") or item.get("durationMs"))
                if isinstance(item, dict)
                else None,
            )
            for item in media_payload
            if isinstance(item, dict)
        ]

    def _metadata(self, raw_ref: str | None, *, raw: dict | list | None = None) -> ProviderMetadata:
        return ProviderMetadata(
            provider_key=self.provider_key,
            fetched_at=datetime.now(UTC).isoformat(),
            raw_payload_ref=raw_ref,
            raw=raw,
        )

    def _extract_list(
        self,
        payload: dict[str, Any] | list[Any],
        *keys: str,
    ) -> list[dict[str, Any]]:
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        for key in keys:
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
            if isinstance(value, dict):
                nested = self._extract_list(value, *keys)
                if nested:
                    return nested
        return []

    def _as_int(self, value: Any) -> int | None:
        if value is None or value == "":
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def _as_bool(self, value: Any) -> bool | None:
        if value is None:
            return None
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() in {"true", "1", "yes"}
        return bool(value)

    def _as_str(self, value: Any) -> str | None:
        if value is None:
            return None
        return str(value)
