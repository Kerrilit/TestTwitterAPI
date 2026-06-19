from pydantic import BaseModel, Field, field_validator

from app.schemas.accounts import Account
from app.schemas.common import ProviderMetadata


class PostMetrics(BaseModel):
    retweets: int | None = None
    replies: int | None = None
    likes: int | None = None
    quotes: int | None = None
    views: int | None = None
    bookmarks: int | None = None


class MediaItem(BaseModel):
    type: str | None = None
    url: str | None = None
    preview_url: str | None = None
    duration_ms: int | None = None


class Post(BaseModel):
    id: str
    url: str | None = None
    text: str | None = None
    created_at: str | None = None
    lang: str | None = None
    author: Account | None = None
    metrics: PostMetrics = Field(default_factory=PostMetrics)
    media: list[MediaItem] = Field(default_factory=list)
    is_reply: bool | None = None
    in_reply_to_id: str | None = None
    conversation_id: str | None = None
    replies: list["Reply"] = Field(default_factory=list)
    provider_metadata: ProviderMetadata | None = None


class Reply(Post):
    parent_post_id: str | None = None


class PostsPageResponse(BaseModel):
    posts: list[Post]
    next_cursor: str | None = None
    has_next_page: bool = False


class RepliesPageResponse(BaseModel):
    replies: list[Reply]
    next_cursor: str | None = None
    has_next_page: bool = False


class AccountPostsPage(BaseModel):
    handle: str
    posts: list[Post]
    next_cursor: str | None = None
    has_next_page: bool = False


class AccountPostsByHandlesRequest(BaseModel):
    handles: list[str] = Field(..., min_length=1, max_length=25)
    limit: int = Field(default=20, ge=1, le=100)
    with_replies: bool = False
    provider_key: str | None = None
    include_raw: bool = False

    @field_validator("handles")
    @classmethod
    def clean_handles(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip().lstrip("@") for item in value if item.strip()]
        if not cleaned:
            raise ValueError("At least one handle is required.")
        return cleaned


class AccountPostsByHandlesResponse(BaseModel):
    accounts: list[AccountPostsPage]


class PostsByIdsRequest(BaseModel):
    ids: list[str] = Field(..., min_length=1, max_length=100)
    provider_key: str | None = None
    include_raw: bool = False

    @field_validator("ids")
    @classmethod
    def clean_ids(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("At least one post id is required.")
        return cleaned


class PostsByIdsResponse(BaseModel):
    posts: list[Post]
