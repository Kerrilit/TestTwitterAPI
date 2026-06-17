from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ProviderMetadata(BaseModel):
    provider_key: str
    fetched_at: str
    raw_payload_ref: str | None = None
    raw: dict | list | None = None


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = None
    has_next_page: bool = False
    provider_metadata: ProviderMetadata | None = None


class CollectionOptions(BaseModel):
    provider_key: str | None = None
    include_raw: bool = False


class ProviderNamedModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class MessageResponse(BaseModel):
    message: str = Field(..., examples=["ok"])
