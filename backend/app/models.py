"""Normalized ORM models for ingested documents and extracted page content."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _new_id() -> str:
    """Return a UUID primary key as a string."""

    return str(uuid4())


class Document(Base):
    """An uploaded answer-sheet document and its extracted pages."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("page_count >= 1", name="ck_documents_page_count_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    page_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="ingested",
        server_default=text("'ingested'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    pages: Mapped[list[DocumentPage]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DocumentPage(Base):
    """A rendered page belonging to an ingested document."""

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number", name="uq_document_pages_number"),
        CheckConstraint("page_number >= 1", name="ck_document_pages_number_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    image_storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)

    document: Mapped[Document] = relationship(back_populates="pages")
    blocks: Mapped[list[ExtractionBlock]] = relationship(
        back_populates="page",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ExtractionBlock(Base):
    """An ordered text, equation, diagram, or sketch extracted from a page."""

    __tablename__ = "extraction_blocks"
    __table_args__ = (
        CheckConstraint(
            "block_type IN ('txt', 'eq', 'diag', 'sketch')",
            name="ck_extraction_blocks_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    page_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("document_pages.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    block_type: Mapped[str] = mapped_column(String(16), nullable=False)
    bbox: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    markdown_content: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="",
        server_default=text("''"),
    )
    crop_storage_key: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    page: Mapped[DocumentPage] = relationship(back_populates="blocks")
