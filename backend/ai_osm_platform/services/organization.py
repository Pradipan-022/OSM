from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ai_osm_platform.db.models import (
    Assessment,
    EvaluatorAssignment,
    OrganizationProfile,
    Subject,
    SubjectVariant,
    User,
)
from ai_osm_platform.schemas.organization import (
    AssignmentCreate,
    AssignmentRead,
    EvaluatorAssignmentRead,
    OrganizationProfileRead,
    OrganizationProfileUpdate,
    SubjectCreate,
    SubjectRead,
    SubjectVariantCreate,
    SubjectVariantRead,
)


def get_profile(db: Session) -> OrganizationProfileRead | None:
    profile = db.get(OrganizationProfile, 1)
    if profile is None:
        return None
    return OrganizationProfileRead(id=profile.id, name=profile.name)


def save_profile(
    db: Session,
    request: OrganizationProfileUpdate,
) -> OrganizationProfileRead:
    profile = db.get(OrganizationProfile, 1)
    if profile is None:
        profile = OrganizationProfile(id=1, name=request.name)
        db.add(profile)
    else:
        profile.name = request.name
    db.commit()
    db.refresh(profile)
    return OrganizationProfileRead(id=profile.id, name=profile.name)


def _subject_read(subject: Subject) -> SubjectRead:
    return SubjectRead(
        id=subject.id,
        name=subject.name,
        variants=[
            SubjectVariantRead(id=variant.id, code=variant.code)
            for variant in subject.variants
        ],
    )


def list_subjects(db: Session) -> list[SubjectRead]:
    subjects = db.scalars(
        select(Subject)
        .options(selectinload(Subject.variants))
        .order_by(Subject.name)
    ).all()
    return [_subject_read(subject) for subject in subjects]


def create_subject(db: Session, request: SubjectCreate) -> SubjectRead:
    existing = db.scalar(
        select(Subject.id).where(func.lower(Subject.name) == request.name.lower())
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A subject with this name already exists.",
        )

    subject = Subject(
        name=request.name,
        variants=[SubjectVariant(code=code) for code in request.variants],
    )
    db.add(subject)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The subject or one of its variants already exists.",
        ) from None
    db.refresh(subject)
    return _subject_read(subject)


def add_subject_variant(
    db: Session,
    subject_id: int,
    request: SubjectVariantCreate,
) -> SubjectVariantRead:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subject not found.",
        )

    variant = SubjectVariant(subject_id=subject_id, code=request.code)
    db.add(variant)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This variant already exists for the subject.",
        ) from None
    db.refresh(variant)
    return SubjectVariantRead(id=variant.id, code=variant.code)


def delete_subject_variant(db: Session, variant_id: int) -> None:
    variant = db.get(SubjectVariant, variant_id)
    if variant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subject variant not found.",
        )
    assignment_id = db.scalar(
        select(EvaluatorAssignment.id)
        .where(EvaluatorAssignment.variant_id == variant_id)
        .limit(1)
    )
    if assignment_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Remove evaluator assignments before deleting this variant.",
        )
    assessment_id = db.scalar(
        select(Assessment.id)
        .where(Assessment.variant_id == variant_id)
        .limit(1)
    )
    if assessment_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This variant has assessment history and cannot be deleted.",
        )
    db.delete(variant)
    db.commit()


def delete_subject(db: Session, subject_id: int) -> None:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subject not found.",
        )
    assignment_id = db.scalar(
        select(EvaluatorAssignment.id)
        .join(SubjectVariant, SubjectVariant.id == EvaluatorAssignment.variant_id)
        .where(SubjectVariant.subject_id == subject_id)
        .limit(1)
    )
    if assignment_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Remove evaluator assignments before deleting this subject.",
        )
    assessment_id = db.scalar(
        select(Assessment.id)
        .join(SubjectVariant, SubjectVariant.id == Assessment.variant_id)
        .where(SubjectVariant.subject_id == subject_id)
        .limit(1)
    )
    if assessment_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This subject has assessment history and cannot be deleted.",
        )
    db.delete(subject)
    db.commit()


def _assignment_read(
    assignment: EvaluatorAssignment,
    user: User,
    subject: Subject,
    variant: SubjectVariant,
) -> AssignmentRead:
    return AssignmentRead(
        id=assignment.id,
        evaluator_email=user.email,
        evaluator_active=user.is_active,
        subject_id=subject.id,
        subject_name=subject.name,
        variant_id=variant.id,
        variant_code=variant.code,
    )


def list_assignments(db: Session) -> list[AssignmentRead]:
    rows = db.execute(
        select(EvaluatorAssignment, User, Subject, SubjectVariant)
        .join(User, User.email == EvaluatorAssignment.evaluator_email)
        .join(SubjectVariant, SubjectVariant.id == EvaluatorAssignment.variant_id)
        .join(Subject, Subject.id == SubjectVariant.subject_id)
        .order_by(Subject.name, SubjectVariant.code, User.email)
    ).all()
    return [
        _assignment_read(assignment, user, subject, variant)
        for assignment, user, subject, variant in rows
    ]


def create_assignment(db: Session, request: AssignmentCreate) -> AssignmentRead:
    user = db.get(User, request.evaluator_email)
    if user is None or user.role != "evaluator":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluator account not found.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Reactivate this evaluator before assigning a variant.",
        )

    variant = db.get(SubjectVariant, request.variant_id)
    if variant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subject variant not found.",
        )
    subject = db.get(Subject, variant.subject_id)
    assignment = EvaluatorAssignment(
        evaluator_email=user.email,
        variant_id=variant.id,
    )
    db.add(assignment)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This evaluator is already assigned to the subject variant.",
        ) from None
    db.refresh(assignment)
    return _assignment_read(assignment, user, subject, variant)


def delete_assignment(db: Session, assignment_id: int) -> None:
    assignment = db.get(EvaluatorAssignment, assignment_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluator assignment not found.",
        )
    db.delete(assignment)
    db.commit()


def list_evaluator_assignments(
    db: Session,
    evaluator_email: str,
) -> list[EvaluatorAssignmentRead]:
    rows = db.execute(
        select(EvaluatorAssignment, Subject, SubjectVariant)
        .join(SubjectVariant, SubjectVariant.id == EvaluatorAssignment.variant_id)
        .join(Subject, Subject.id == SubjectVariant.subject_id)
        .where(EvaluatorAssignment.evaluator_email == evaluator_email)
        .order_by(Subject.name, SubjectVariant.code)
    ).all()
    return [
        EvaluatorAssignmentRead(
            id=assignment.id,
            variant_id=variant.id,
            subject_name=subject.name,
            variant_code=variant.code,
        )
        for assignment, subject, variant in rows
    ]
