"""Per-key citation data for Zotero integrations and citation-key consumers."""

from typing import Any, Literal

from pydantic import BaseModel

from zotero_mcp.presentation import _FieldsSetModel


class CitationItemError(BaseModel):
    code: str
    message: str


class CitationWarning(BaseModel):
    code: Literal["DUPLICATE_CITATION_KEY"]
    message: str
    item_keys: list[str]


class CitationItemSuccess(_FieldsSetModel):
    index: int
    key: str
    status: Literal["ok"]
    uri: str
    select_link: str
    citation_key: str | None
    item_type: str
    title: str
    csl: dict[str, Any]
    warnings: list[CitationWarning] | None = None


class CitationItemFailure(BaseModel):
    index: int
    key: str
    status: Literal["error"]
    error: CitationItemError
    # Set for child notes, attachments and annotations: the item to use instead.
    parent_key: str | None = None


class CitationItemsResult(BaseModel):
    items: list[CitationItemSuccess | CitationItemFailure]
