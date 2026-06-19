import asyncio
import base64
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from pydantic import AliasChoices, AliasPath, BaseModel, ConfigDict, Field, field_validator

from app.core.errors import ProviderBadResponseError, ProviderNotConfiguredError
from app.core.http import RetryingHttpClient
from app.providers.base import XProvider
from app.repositories.raw_payloads import RawPayloadRepository
from app.schemas.accounts import Account
from app.schemas.common import Page, ProviderMetadata
from app.schemas.posts import MediaItem, Post, Reply
from app.utils.dates import append_date_filters_to_query
from app.utils.twitter import (
    canonical_post_url,
    canonical_profile_url,
    clean_handle,
    extract_post_id,
)


@dataclass(frozen=True)
class TwitterApiIoConfig:
    api_key: str
    base_url: str


@dataclass(frozen=True)
class DecodedCursor:
    provider_cursor: str | None
    offset: int


@dataclass(frozen=True)
class SlicedPage:
    items: list[dict[str, Any]]
    next_cursor: str | None
    has_next_page: bool


class TwitterApiIoMediaPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str | None = None
    url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("url", "media_url_https", "mediaUrl"),
    )
    preview_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("preview_image_url", "thumbnailUrl"),
    )
    duration_ms: int | None = Field(
        default=None,
        validation_alias=AliasChoices("duration_millis", "durationMs"),
    )


class TwitterApiIoTweetMediaPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    media: list[TwitterApiIoMediaPayload] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "media",
            AliasPath("extendedEntities", "media"),
            AliasPath("extendedEntities", "items"),
        ),
    )

    @field_validator("media", mode="before")
    @classmethod
    def normalize_media(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return value.get("media") or value.get("items") or []
        return value or []


class TwitterApiIoProvider(XProvider):
    provider_key = "twitterapi_io"

    def __init__(
        self,
        *,
        config: TwitterApiIoConfig,
        http_client: RetryingHttpClient,
        raw_payloads: RawPayloadRepository,
    ) -> None:
        if not config.api_key:
            raise ProviderNotConfiguredError(
                "TWITTERAPI_IO_API_KEY is required for twitterapi_io provider."
            )
        self._api_key = config.api_key
        self._http_client = http_client
        self._raw_payloads = raw_payloads
        self._base_url = config.base_url.rstrip("/")

    async def get_accounts(self, handles: list[str], *, include_raw: bool = False) -> list[Account]:
        async def get_account(handle: str) -> Account:
            payload, raw_ref = await self._get_json(
                "get_account",
                "/twitter/user/info",
                params={"userName": clean_handle(handle)},
            )
            return self._normalize_account(payload, raw_ref=raw_ref, include_raw=include_raw)

        return await asyncio.gather(*(get_account(handle) for handle in handles))

    async def search_accounts(
        self,
        query: str,
        *,
        limit: int,
        cursor: str | None = None,
        include_raw: bool = False,
    ) -> Page[Account]:
        decoded_cursor = self._decode_cursor(cursor)
        params: dict[str, Any] = {"query": query}
        if decoded_cursor.provider_cursor:
            params["cursor"] = decoded_cursor.provider_cursor
        payload, raw_ref = await self._get_json(
            "search_accounts",
            "/twitter/user/search",
            params=params,
        )
        users = self._extract_list(payload, "users", "data")
        sliced = self._slice_provider_page(
            users,
            limit=limit,
            current_provider_cursor=decoded_cursor.provider_cursor,
            current_offset=decoded_cursor.offset,
            provider_next_cursor=self._provider_next_cursor(payload),
            provider_has_next_page=self._provider_has_next_page(payload),
        )
        accounts = [
            self._normalize_account(item, raw_ref=raw_ref, include_raw=include_raw)
            for item in sliced.items
        ]
        return Page(
            items=accounts,
            next_cursor=sliced.next_cursor,
            has_next_page=sliced.has_next_page,
            provider_metadata=self._metadata(raw_ref, raw=payload if include_raw else None),
        )

    async def get_account_posts(
        self,
        handle: str,
        *,
        limit: int,
        cursor: str | None = None,
        with_replies: bool = False,
        include_raw: bool = False,
    ) -> Page[Post]:
        decoded_cursor = self._decode_cursor(cursor)
        params: dict[str, Any] = {"userName": clean_handle(handle)}
        if with_replies:
            params["includeReplies"] = True
        if decoded_cursor.provider_cursor:
            params["cursor"] = decoded_cursor.provider_cursor
        payload, raw_ref = await self._get_json(
            "get_account_posts",
            "/twitter/user/last_tweets",
            params=params,
        )
        tweets = self._extract_list(payload, "tweets", "data")
        sliced = self._slice_provider_page(
            tweets,
            limit=limit,
            current_provider_cursor=decoded_cursor.provider_cursor,
            current_offset=decoded_cursor.offset,
            provider_next_cursor=self._provider_next_cursor(payload),
            provider_has_next_page=self._provider_has_next_page(payload),
        )
        posts = [
            self._normalize_post(item, raw_ref=raw_ref, include_raw=include_raw)
            for item in sliced.items
        ]

        return Page(
            items=posts,
            next_cursor=sliced.next_cursor,
            has_next_page=sliced.has_next_page,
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
            self._normalize_post(item, raw_ref=raw_ref, include_raw=include_raw) for item in tweets
        ]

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
        decoded_cursor = self._decode_cursor(cursor)
        params: dict[str, Any] = {
            "query": append_date_filters_to_query(
                query,
                since_date=since_date,
                until_date=until_date,
            ),
            "queryType": query_type,
        }
        if decoded_cursor.provider_cursor:
            params["cursor"] = decoded_cursor.provider_cursor
        payload, raw_ref = await self._get_json(
            "search_posts",
            "/twitter/tweet/advanced_search",
            params=params,
        )
        tweets = self._extract_list(payload, "tweets", "data")
        sliced = self._slice_provider_page(
            tweets,
            limit=limit,
            current_provider_cursor=decoded_cursor.provider_cursor,
            current_offset=decoded_cursor.offset,
            provider_next_cursor=self._provider_next_cursor(payload),
            provider_has_next_page=self._provider_has_next_page(payload),
        )
        posts = [
            self._normalize_post(item, raw_ref=raw_ref, include_raw=include_raw)
            for item in sliced.items
        ]
        return Page(
            items=posts,
            next_cursor=sliced.next_cursor,
            has_next_page=sliced.has_next_page,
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
        decoded_cursor = self._decode_cursor(cursor)
        params: dict[str, Any] = {"tweetId": extract_post_id(post_id)}
        if decoded_cursor.provider_cursor:
            params["cursor"] = decoded_cursor.provider_cursor
        payload, raw_ref = await self._get_json(
            "get_replies",
            "/twitter/tweet/replies",
            params=params,
        )
        tweets = self._extract_list(payload, "tweets", "replies", "data")
        sliced = self._slice_provider_page(
            tweets,
            limit=limit,
            current_provider_cursor=decoded_cursor.provider_cursor,
            current_offset=decoded_cursor.offset,
            provider_next_cursor=self._provider_next_cursor(payload),
            provider_has_next_page=self._provider_has_next_page(payload),
        )
        replies = [
            self._normalize_reply(
                item,
                parent_post_id=extract_post_id(post_id),
                raw_ref=raw_ref,
                include_raw=include_raw,
            )
            for item in sliced.items
        ]
        return Page(
            items=replies,
            next_cursor=sliced.next_cursor,
            has_next_page=sliced.has_next_page,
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
            headers={"X-API-Key": self._api_key},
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
        return Account(
            id=self._as_str(user.get("id") or user.get("rest_id")),
            username=username,
            display_name=user.get("name") or user.get("displayName"),
            description=user.get("description") or user.get("bio"),
            url=user.get("url") or canonical_profile_url(username),
            followers_count=self._as_int(user.get("followers") or user.get("followersCount")),
            following_count=self._as_int(user.get("following") or user.get("followingCount")),
            posts_count=self._as_int(
                user.get("statusesCount") or user.get("tweetCount") or user.get("postsCount")
            ),
            avatar_url=(
                user.get("profilePicture")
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
        parsed = TwitterApiIoTweetMediaPayload.model_validate(payload)
        return [MediaItem(**item.model_dump()) for item in parsed.media]

    def _metadata(self, raw_ref: str | None, *, raw: dict | list | None = None) -> ProviderMetadata:
        return ProviderMetadata(
            provider_key=self.provider_key,
            fetched_at=datetime.now(UTC).isoformat(),
            raw_payload_ref=raw_ref,
            raw=raw,
        )

    def _decode_cursor(self, cursor: str | None) -> DecodedCursor:
        if not cursor:
            return DecodedCursor(provider_cursor=None, offset=0)
        if not cursor.startswith("twapi:"):
            return DecodedCursor(provider_cursor=cursor, offset=0)

        try:
            encoded = cursor.removeprefix("twapi:")
            raw = base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8")
            payload = json.loads(raw)
        except (ValueError, TypeError, json.JSONDecodeError):
            return DecodedCursor(provider_cursor=cursor, offset=0)

        provider_cursor = payload.get("provider_cursor")
        offset = payload.get("offset", 0)
        return DecodedCursor(
            provider_cursor=provider_cursor if isinstance(provider_cursor, str) else None,
            offset=offset if isinstance(offset, int) and offset >= 0 else 0,
        )

    def _encode_cursor(self, provider_cursor: str | None, offset: int) -> str:
        payload = {
            "provider_cursor": provider_cursor,
            "offset": offset,
        }
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        return f"twapi:{base64.urlsafe_b64encode(raw).decode('ascii')}"

    def _slice_provider_page(
        self,
        items: list[dict[str, Any]],
        *,
        limit: int,
        current_provider_cursor: str | None,
        current_offset: int,
        provider_next_cursor: str | None,
        provider_has_next_page: bool,
    ) -> SlicedPage:
        start = min(current_offset, len(items))
        end = min(start + limit, len(items))
        page_items = items[start:end]

        if end < len(items):
            return SlicedPage(
                items=page_items,
                next_cursor=self._encode_cursor(current_provider_cursor, end),
                has_next_page=True,
            )

        if provider_next_cursor:
            return SlicedPage(
                items=page_items,
                next_cursor=self._encode_cursor(provider_next_cursor, 0),
                has_next_page=True,
            )

        return SlicedPage(
            items=page_items,
            next_cursor=None,
            has_next_page=provider_has_next_page,
        )

    def _provider_next_cursor(self, payload: dict[str, Any] | list[Any]) -> str | None:
        if not isinstance(payload, dict):
            return None
        value = payload.get("next_cursor") or payload.get("nextCursor")
        return value if isinstance(value, str) and value else None

    def _provider_has_next_page(self, payload: dict[str, Any] | list[Any]) -> bool:
        if not isinstance(payload, dict):
            return False
        return bool(payload.get("has_next_page") or payload.get("hasNextPage"))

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
