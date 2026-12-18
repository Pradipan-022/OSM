"""Pydantic API and compact extraction schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMOut(BaseModel):
    """Base schema for API responses backed by ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class BlockOut(ORMOut):
    """An extracted content block and optional crop image URL."""

    id: str
    order_index: int
    block_type: str
    bbox: list[int]
    markdown_content: str
    crop_url: str | None = None


class PageOut(ORMOut):
    """A rendered document page with its extracted blocks."""

    id: str
    page_number: int
    width: int
    height: int
    image_url: str
    blocks: list[BlockOut] = Field(default_factory=list)


class DocumentSummaryOut(ORMOut):
    """A compact document representation for listing and detail responses."""

    id: str
    filename: str
    mime_type: str
    file_size_bytes: int
    page_count: int
    status: str
    created_at: datetime


class DocumentDetailOut(DocumentSummaryOut):
    """A document and its rendered pages."""

    pages: list[PageOut] = Field(default_factory=list)


class LeanBlock(BaseModel):
    """A token-efficient extracted text, equation, diagram, or sketch block."""

    t: Literal["t", "e", "d", "s"]
    b: list[int]
    m: str


class LeanPageExtraction(BaseModel):
    """Token-efficient extraction result for one page."""

    blocks: list[LeanBlock]
