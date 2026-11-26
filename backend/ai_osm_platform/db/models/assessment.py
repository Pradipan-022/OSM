from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ai_osm_platform.db.base import Base


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    variant_id: Mapped[int] = mapped_column(
        ForeignKey("subject_variants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    context_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    assets: Mapped[list["AssessmentAsset"]] = relationship(
        back_populates="assessment",
        cascade="all, delete-orphan",
    )
    answer_sets: Mapped[list["AnswerSet"]] = relationship(
        back_populates="assessment",
        cascade="all, delete-orphan",
    )


class AssessmentAsset(Base):
    __tablename__ = "assessment_assets"
    __table_args__ = (
        CheckConstraint(
            "role IN ('question_paper', 'context')",
            name="ck_assessment_asset_role",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    preview_object_key: Mapped[str | None] = mapped_column(String(512), unique=True)
    preview_content_type: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    assessment: Mapped[Assessment] = relationship(back_populates="assets")


class AnswerSet(Base):
    __tablename__ = "answer_sets"
    __table_args__ = (
        UniqueConstraint("assessment_id", "version", name="uq_answer_set_version"),
        Index(
            "uq_answer_sets_one_published_per_assessment",
            "assessment_id",
            unique=True,
            sqlite_where=text("status = 'published'"),
            postgresql_where=text("status = 'published'"),
        ),
        CheckConstraint(
            "status IN ('draft', 'reviewed', 'published', 'superseded')",
            name="ck_answer_set_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="draft",
    )
    context_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    generated_by: Mapped[str] = mapped_column(
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewed_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.email", ondelete="RESTRICT"),
    )
    published_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.email", ondelete="RESTRICT"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assessment: Mapped[Assessment] = relationship(back_populates="answer_sets")
    items: Mapped[list["AnswerItem"]] = relationship(
        back_populates="answer_set",
        cascade="all, delete-orphan",
        order_by="AnswerItem.position",
    )


class AnswerItem(Base):
    __tablename__ = "answer_items"
    __table_args__ = (
        UniqueConstraint("answer_set_id", "position", name="uq_answer_item_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    answer_set_id: Mapped[int] = mapped_column(
        ForeignKey("answer_sets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    question_label: Mapped[str] = mapped_column(String(100), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    rubric: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    total_marks: Mapped[int | None] = mapped_column(Integer)
    source_regions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    answer_set: Mapped[AnswerSet] = relationship(back_populates="items")
