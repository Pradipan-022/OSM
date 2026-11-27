import logging
from io import BytesIO
from uuid import uuid4

from fastapi import HTTPException, status
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ai_osm_platform.core.config import MAX_CONTEXT_TEXT_CHARS
from ai_osm_platform.db.models import AnswerEvaluation, User
from ai_osm_platform.schemas.answer_evaluations import (
    AnswerEvaluationRead,
    AnswerEvaluationSummary,
)
from ai_osm_platform.services.documents import PreparedUpload
from ai_osm_platform.services.minio_storage import (
    StorageError,
    read_object,
    remove_object,
    store_object,
)

logger = logging.getLogger(__name__)


def _read_evaluation(evaluation: AnswerEvaluation) -> AnswerEvaluationRead:
    return AnswerEvaluationRead(
        id=evaluation.id,
        original_filename=evaluation.original_filename,
        page_count=evaluation.page_count,
        approved_by=evaluation.approved_by,
        created_at=evaluation.created_at,
        extracted_text=evaluation.extracted_text,
        content_url=(
            f"/api/admin/answer-evaluations/{evaluation.id}/content"
        ),
    )


def list_answer_evaluations(
    db: Session,
) -> list[AnswerEvaluationSummary]:
    evaluations = db.scalars(
        select(AnswerEvaluation).order_by(
            AnswerEvaluation.created_at.desc(),
            AnswerEvaluation.id.desc(),
        )
    ).all()
    return [
        AnswerEvaluationSummary(
            id=evaluation.id,
            original_filename=evaluation.original_filename,
            page_count=evaluation.page_count,
            approved_by=evaluation.approved_by,
            created_at=evaluation.created_at,
        )
        for evaluation in evaluations
    ]


def get_answer_evaluation(
    db: Session,
    evaluation_id: int,
) -> AnswerEvaluationRead:
    evaluation = db.get(AnswerEvaluation, evaluation_id)
    if evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approved answer extraction not found.",
        )
    return _read_evaluation(evaluation)


def approve_answer_evaluation(
    db: Session,
    user: User,
    upload: PreparedUpload,
    extracted_text: str,
) -> AnswerEvaluationRead:
    normalized_text = extracted_text.strip()
    if not normalized_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Add or correct the extracted answer text before approving.",
        )
    if len(normalized_text) > MAX_CONTEXT_TEXT_CHARS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Extracted text is limited to {MAX_CONTEXT_TEXT_CHARS} characters.",
        )

    page_count = len(PdfReader(BytesIO(upload.data)).pages)
    object_key = f"answer-evaluations/{uuid4().hex}/{uuid4().hex}.pdf"
    object_stored = False
    try:
        store_object(object_key, upload.data, upload.content_type)
        object_stored = True
        evaluation = AnswerEvaluation(
            original_filename=upload.filename,
            content_type=upload.content_type,
            size_bytes=len(upload.data),
            page_count=page_count,
            object_key=object_key,
            extracted_text=normalized_text,
            approved_by=user.email,
        )
        db.add(evaluation)
        db.commit()
        db.refresh(evaluation)
    except (StorageError, SQLAlchemyError):
        db.rollback()
        if object_stored:
            try:
                remove_object(object_key)
            except StorageError:
                logger.exception(
                    "Could not clean up an answer-evaluation PDF after a failed save."
                )
        raise
    return _read_evaluation(evaluation)


def read_answer_evaluation_pdf(
    db: Session,
    evaluation_id: int,
) -> tuple[AnswerEvaluation, bytes]:
    evaluation = db.get(AnswerEvaluation, evaluation_id)
    if evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approved answer extraction not found.",
        )
    return evaluation, read_object(evaluation.object_key)
