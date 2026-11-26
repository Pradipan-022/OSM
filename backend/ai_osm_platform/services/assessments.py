import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from ai_osm_platform.core.config import (
    GEMINI_MODEL,
    MAX_CONTEXT_FILES,
    MAX_CONTEXT_TEXT_CHARS,
)
from ai_osm_platform.db.models import (
    AnswerItem,
    AnswerSet,
    Assessment,
    AssessmentAsset,
    EvaluatorAssignment,
    Subject,
    SubjectVariant,
    User,
)
from ai_osm_platform.schemas.assessments import (
    AnswerSetRead,
    AnswerSetUpdate,
    AssessmentAssetRead,
    AssessmentRead,
    AssessmentSummary,
    GeneratedAnswerDocument,
)
from ai_osm_platform.services.documents import PreparedUpload
from ai_osm_platform.services.gemini import (
    GeminiConfigurationError,
    GeminiGenerationError,
    GeminiServiceUnavailableError,
    generate_model_answers,
)
from ai_osm_platform.services.minio_storage import (
    StorageError,
    read_object,
    remove_object,
    store_object,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AssessmentUpload:
    role: str
    upload: PreparedUpload


def _assert_variant_access(db: Session, user: User, variant_id: int) -> None:
    if user.role == "admin":
        return
    assignment_id = db.scalar(
        select(EvaluatorAssignment.id)
        .where(
            EvaluatorAssignment.evaluator_email == user.email,
            EvaluatorAssignment.variant_id == variant_id,
        )
        .limit(1)
    )
    if assignment_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )


def assert_variant_access(db: Session, user: User, variant_id: int) -> None:
    if db.get(SubjectVariant, variant_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subject variant not found.",
        )
    _assert_variant_access(db, user, variant_id)


def _assessment_query():
    return (
        select(Assessment)
        .options(
            selectinload(Assessment.assets),
            selectinload(Assessment.answer_sets).selectinload(AnswerSet.items),
        )
    )


def _read_assessment(db: Session, assessment: Assessment) -> AssessmentRead:
    variant = db.get(SubjectVariant, assessment.variant_id)
    if variant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment subject variant not found.",
        )
    subject = db.get(Subject, variant.subject_id)
    if subject is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment subject not found.",
        )
    answer_sets = sorted(
        assessment.answer_sets,
        key=lambda answer_set: answer_set.version,
        reverse=True,
    )
    return AssessmentRead(
        id=assessment.id,
        title=assessment.title,
        variant_id=assessment.variant_id,
        subject_name=subject.name,
        variant_code=variant.code,
        context_text=assessment.context_text,
        created_by=assessment.created_by,
        created_at=assessment.created_at,
        assets=[
            AssessmentAssetRead(
                id=asset.id,
                role=asset.role,
                original_filename=asset.original_filename,
                content_type=asset.content_type,
                size_bytes=asset.size_bytes,
                preview_content_type=asset.preview_content_type,
                preview_url=(
                    f"/api/assessments/{assessment.id}/assets/{asset.id}/content"
                    if asset.role == "question_paper"
                    else None
                ),
            )
            for asset in assessment.assets
        ],
        answer_sets=[
            AnswerSetRead.model_validate(answer_set)
            for answer_set in answer_sets
        ],
    )


def list_assessments(db: Session, user: User) -> list[AssessmentSummary]:
    statement = (
        select(Assessment, Subject, SubjectVariant)
        .join(SubjectVariant, SubjectVariant.id == Assessment.variant_id)
        .join(Subject, Subject.id == SubjectVariant.subject_id)
        .options(selectinload(Assessment.answer_sets))
        .order_by(Assessment.created_at.desc(), Assessment.id.desc())
    )
    if user.role != "admin":
        assigned_variants = select(EvaluatorAssignment.variant_id).where(
            EvaluatorAssignment.evaluator_email == user.email
        )
        statement = statement.where(Assessment.variant_id.in_(assigned_variants))

    return [
        AssessmentSummary(
            id=assessment.id,
            title=assessment.title,
            variant_id=variant.id,
            subject_name=subject.name,
            variant_code=variant.code,
            created_by=assessment.created_by,
            created_at=assessment.created_at,
            latest_version=(
                max(answer_set.version for answer_set in assessment.answer_sets)
                if assessment.answer_sets
                else None
            ),
            status=(
                max(assessment.answer_sets, key=lambda item: item.version).status
                if assessment.answer_sets
                else None
            ),
        )
        for assessment, subject, variant in db.execute(statement).all()
    ]


def get_assessment(
    db: Session,
    user: User,
    assessment_id: int,
) -> AssessmentRead:
    assessment = db.scalar(
        _assessment_query().where(Assessment.id == assessment_id)
    )
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )
    _assert_variant_access(db, user, assessment.variant_id)
    return _read_assessment(db, assessment)


def get_assessment_asset(
    db: Session,
    user: User,
    assessment_id: int,
    asset_id: int,
) -> tuple[AssessmentAsset, bytes, str]:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )
    _assert_variant_access(db, user, assessment.variant_id)
    asset = db.scalar(
        select(AssessmentAsset).where(
            AssessmentAsset.id == asset_id,
            AssessmentAsset.assessment_id == assessment_id,
        )
    )
    if asset is None or asset.role != "question_paper":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Question paper not found.",
        )
    object_key = asset.preview_object_key or asset.object_key
    content_type = asset.preview_content_type or asset.content_type
    return asset, read_object(object_key), content_type


def _cleanup_objects(object_keys: list[str]) -> bool:
    succeeded = True
    for object_key in object_keys:
        try:
            remove_object(object_key)
        except StorageError:
            logger.exception("Could not clean up an unreferenced MinIO object.")
            succeeded = False
    return succeeded


def create_assessment(
    db: Session,
    user: User,
    title: str,
    variant_id: int,
    context_text: str,
    uploads: list[AssessmentUpload],
) -> AssessmentRead:
    title = title.strip()
    if not title or len(title) > 200:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Assessment title must contain 1 to 200 characters.",
        )
    if len(context_text) > MAX_CONTEXT_TEXT_CHARS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Context is limited to {MAX_CONTEXT_TEXT_CHARS} characters.",
        )
    if sum(upload.role == "context" for upload in uploads) > MAX_CONTEXT_FILES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"An assessment may have up to {MAX_CONTEXT_FILES} context files.",
        )
    if sum(upload.role == "question_paper" for upload in uploads) != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide exactly one question paper.",
        )

    assert_variant_access(db, user, variant_id)

    assessment = Assessment(
        title=title,
        variant_id=variant_id,
        context_text=context_text.strip(),
        created_by=user.email,
    )
    stored_keys: list[str] = []
    db.add(assessment)
    try:
        db.flush()
        assessment_key = uuid4().hex
        for item in uploads:
            extension = Path(item.upload.filename).suffix.lower()
            object_key = f"assessments/{assessment_key}/{uuid4().hex}{extension}"
            store_object(object_key, item.upload.data, item.upload.content_type)
            stored_keys.append(object_key)

            preview_object_key = None
            if item.upload.preview_data is not None:
                preview_object_key = (
                    f"assessments/{assessment_key}/{uuid4().hex}.preview.pdf"
                )
                store_object(
                    preview_object_key,
                    item.upload.preview_data,
                    item.upload.preview_content_type or "application/pdf",
                )
                stored_keys.append(preview_object_key)

            db.add(
                AssessmentAsset(
                    assessment_id=assessment.id,
                    role=item.role,
                    original_filename=item.upload.filename,
                    content_type=item.upload.content_type,
                    size_bytes=len(item.upload.data),
                    object_key=object_key,
                    preview_object_key=preview_object_key,
                    preview_content_type=item.upload.preview_content_type,
                )
            )
        db.commit()
    except StorageError as error:
        db.rollback()
        _cleanup_objects(stored_keys)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except SQLAlchemyError:
        db.rollback()
        _cleanup_objects(stored_keys)
        raise

    return get_assessment(db, user, assessment.id)


def delete_assessment(
    db: Session,
    user: User,
    assessment_id: int,
) -> bool:
    assessment = db.scalar(
        _assessment_query().where(Assessment.id == assessment_id)
    )
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )
    _assert_variant_access(db, user, assessment.variant_id)
    object_keys = [
        object_key
        for asset in assessment.assets
        for object_key in (asset.object_key, asset.preview_object_key)
        if object_key is not None
    ]
    db.delete(assessment)
    db.commit()
    return _cleanup_objects(object_keys)


def update_assessment_context(
    db: Session,
    user: User,
    assessment_id: int,
    title: str,
    context_text: str,
) -> AssessmentRead:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )
    _assert_variant_access(db, user, assessment.variant_id)
    normalized_title = title.strip()
    if not normalized_title or len(normalized_title) > 200:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Assessment title must contain 1 to 200 characters.",
        )
    if len(context_text) > MAX_CONTEXT_TEXT_CHARS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Context is limited to {MAX_CONTEXT_TEXT_CHARS} characters.",
        )
    assessment.title = normalized_title
    assessment.context_text = context_text.strip()
    db.commit()
    return get_assessment(db, user, assessment_id)


def generate_assessment_answers(
    db: Session,
    user: User,
    assessment_id: int,
) -> AnswerSetRead:
    assessment = db.scalar(
        _assessment_query().where(Assessment.id == assessment_id)
    )
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )
    _assert_variant_access(db, user, assessment.variant_id)

    try:
        generated: GeneratedAnswerDocument = generate_model_answers(
            assessment.assets,
            assessment.context_text,
        )
    except StorageError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except GeminiConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except GeminiServiceUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except GeminiGenerationError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error

    current_version = db.scalar(
        select(func.max(AnswerSet.version)).where(
            AnswerSet.assessment_id == assessment_id
        )
    ) or 0
    answer_set = AnswerSet(
        assessment_id=assessment_id,
        version=current_version + 1,
        status="draft",
        context_text=assessment.context_text,
        model_name=GEMINI_MODEL,
        generated_by=user.email,
        items=[
            AnswerItem(
                position=position,
                question_label=question.question_label,
                question_text=question.question_text,
                answer_text=question.answer_text,
                rubric=[criterion.model_dump() for criterion in question.rubric],
                total_marks=question.total_marks,
                source_regions=[
                    region.model_dump() for region in question.source_regions
                ],
            )
            for position, question in enumerate(generated.questions)
        ],
    )
    db.add(answer_set)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another answer set was generated at the same time. Please retry.",
        ) from None
    db.refresh(answer_set)
    return AnswerSetRead.model_validate(answer_set)


def _get_answer_set(
    db: Session,
    user: User,
    assessment_id: int,
    answer_set_id: int,
) -> AnswerSet:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )
    _assert_variant_access(db, user, assessment.variant_id)
    answer_set = db.scalar(
        select(AnswerSet)
        .options(selectinload(AnswerSet.items))
        .where(
            AnswerSet.id == answer_set_id,
            AnswerSet.assessment_id == assessment_id,
        )
    )
    if answer_set is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Model-answer set not found.",
        )
    return answer_set


def delete_answer_set(
    db: Session,
    user: User,
    assessment_id: int,
    answer_set_id: int,
) -> None:
    answer_set = _get_answer_set(db, user, assessment_id, answer_set_id)
    db.delete(answer_set)
    db.commit()


def update_answer_set(
    db: Session,
    user: User,
    assessment_id: int,
    answer_set_id: int,
    request: AnswerSetUpdate,
) -> AnswerSetRead:
    answer_set = _get_answer_set(db, user, assessment_id, answer_set_id)
    if answer_set.status in {"published", "superseded"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Published answer sets cannot be edited.",
        )
    items_by_id = {item.id: item for item in answer_set.items}
    updates_by_id = {item.id: item for item in request.items}
    if len(updates_by_id) != len(request.items) or updates_by_id.keys() != items_by_id.keys():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Submit every answer exactly once when saving edits.",
        )

    for item_id, update in updates_by_id.items():
        item = items_by_id[item_id]
        item.answer_text = update.answer_text.strip()
        if not item.answer_text:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Model answers cannot be empty.",
            )
        item.rubric = [criterion.model_dump() for criterion in update.rubric]
        item.total_marks = update.total_marks
    answer_set.status = "draft"
    answer_set.reviewed_by = None
    answer_set.reviewed_at = None
    db.commit()
    db.refresh(answer_set)
    return AnswerSetRead.model_validate(answer_set)


def mark_answer_set_reviewed(
    db: Session,
    user: User,
    assessment_id: int,
    answer_set_id: int,
) -> AnswerSetRead:
    answer_set = _get_answer_set(db, user, assessment_id, answer_set_id)
    if answer_set.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a draft answer set can be marked reviewed.",
        )
    answer_set.status = "reviewed"
    answer_set.reviewed_by = user.email
    answer_set.reviewed_at = datetime.now(UTC)
    db.commit()
    db.refresh(answer_set)
    return AnswerSetRead.model_validate(answer_set)


def publish_answer_set(
    db: Session,
    user: User,
    assessment_id: int,
    answer_set_id: int,
) -> AnswerSetRead:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required to publish model answers.",
        )
    answer_set = _get_answer_set(db, user, assessment_id, answer_set_id)
    if answer_set.status != "reviewed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a reviewed answer set can be published.",
        )
    previous_published = db.scalars(
        select(AnswerSet).where(
            AnswerSet.assessment_id == assessment_id,
            AnswerSet.status == "published",
        )
    ).all()
    for previous in previous_published:
        previous.status = "superseded"
    answer_set.status = "published"
    answer_set.published_by = user.email
    answer_set.published_at = datetime.now(UTC)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another answer set was published concurrently. Please retry.",
        ) from None
    db.refresh(answer_set)
    return AnswerSetRead.model_validate(answer_set)
