from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ai_osm_platform.db.base import Base


class OrganizationProfile(Base):
    __tablename__ = "organization_profiles"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_single_organization_profile"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("name", name="uq_subjects_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    variants: Mapped[list["SubjectVariant"]] = relationship(
        back_populates="subject",
        cascade="all, delete-orphan",
        order_by="SubjectVariant.code",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class SubjectVariant(Base):
    __tablename__ = "subject_variants"
    __table_args__ = (
        UniqueConstraint("subject_id", "code", name="uq_subject_variant_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    subject: Mapped[Subject] = relationship(back_populates="variants")


class EvaluatorAssignment(Base):
    __tablename__ = "evaluator_assignments"
    __table_args__ = (
        UniqueConstraint(
            "evaluator_email",
            "variant_id",
            name="uq_evaluator_variant_assignment",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    evaluator_email: Mapped[str] = mapped_column(
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )
    variant_id: Mapped[int] = mapped_column(
        ForeignKey("subject_variants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
