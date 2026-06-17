from pydantic import BaseModel, Field

from app.schemas.common import ProviderMetadata


class Account(BaseModel):
    id: str | None = None
    username: str
    display_name: str | None = None
    description: str | None = None
    url: str | None = None
    followers_count: int | None = None
    following_count: int | None = None
    posts_count: int | None = None
    avatar_url: str | None = None
    location: str | None = None
    verified: bool | None = None
    created_at: str | None = None
    provider_metadata: ProviderMetadata | None = None


class AccountsResponse(BaseModel):
    accounts: list[Account]


class AccountSearchResponse(BaseModel):
    accounts: list[Account]
    next_cursor: str | None = None
    has_next_page: bool = False


class DefaultAccountsQuery(BaseModel):
    include_raw: bool = Field(default=False)
    provider_key: str | None = Field(default=None)
