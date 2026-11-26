from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status

from ai_osm_platform.api.dependencies import AdminUser, CurrentUser
from ai_osm_platform.core.config import (
    MAX_CONTEXT_FILES,
    MAX_CONTEXT_TEXT_CHARS,
    MAX_UPLOAD_BYTES,
)
from ai_osm_platform.db.session import DatabaseSession
from ai_osm_platform.schemas.assessments import (
    AnswerSetRead,
    AnswerSetUpdate,
    AssessmentDeleteResult,
    AssessmentRead,
    AssessmentSummary,
    AssessmentUpdate,
)
from ai_osm_platform.services.assessments import (
    AssessmentUpload,
    assert_variant_access,
    create_assessment,
    delete_answer_set,
    delete_assessment,
    generate_assessment_answers,
    get_assessment,
    get_assessment_asset,
    list_assessments,
    mark_answer_set_reviewed,
    publish_answer_set,
    update_answer_set,
    update_assessment_context,
)
from ai_osm_platform.services.documents import (
    DocumentValidationError,
    prepare_upload,
)
from ai_osm_platform.services.minio_storage import StorageError

router = APIRouter()


def _read_upload(
    upload: UploadFile,
    role: Literal["question_paper", "context"],
) -> AssessmentUpload:
    data = upload.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        max_megabytes = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Each file is limited to {max_megabytes} MB.",
        )
    try:
        prepared = prepare_upload(upload.filename or "", data, role)
    except DocumentValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    return AssessmentUpload(role=role, upload=prepared)


@router.get("", response_model=list[AssessmentSummary])
def read_assessments(
    user: CurrentUser,
    db: DatabaseSession,
) -> list[AssessmentSummary]:
    return list_assessments(db, user)


@router.post("", response_model=AssessmentRead, status_code=201)
def add_assessment(
    user: CurrentUser,
    db: DatabaseSession,
    title: Annotated[str, Form(min_length=1, max_length=200)],
    variant_id: Annotated[int, Form(gt=0)],
    question_paper: Annotated[UploadFile, File()],
    context_text: Annotated[str, Form(max_length=MAX_CONTEXT_TEXT_CHARS)] = "",
    context_files: Annotated[list[UploadFile] | None, File()] = None,
) -> AssessmentRead:
    files = context_files or []
    if len(files) > MAX_CONTEXT_FILES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"An assessment may have up to {MAX_CONTEXT_FILES} context files.",
        )
    assert_variant_access(db, user, variant_id)
    uploads = [_read_upload(question_paper, "question_paper")]
    uploads.extend(_read_upload(upload, "context") for upload in files)
    try:
        return create_assessment(
            db,
            user,
            title,
            variant_id,
            context_text,
            uploads,
        )
    except StorageError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error


@router.get("/{assessment_id}", response_model=AssessmentRead)
def read_assessment(
    assessment_id: int,
    user: CurrentUser,
    db: DatabaseSession,
) -> AssessmentRead:
    return get_assessment(db, user, assessment_id)


@router.put("/{assessment_id}", response_model=AssessmentRead)
def update_assessment(
    assessment_id: int,
    request: AssessmentUpdate,
    user: CurrentUser,
    db: DatabaseSession,
) -> AssessmentRead:
    return update_assessment_context(
        db,
        user,
        assessment_id,
        request.title,
        request.context_text,
    )


@router.delete("/{assessment_id}", response_model=AssessmentDeleteResult)
def remove_assessment(
    assessment_id: int,
    user: AdminUser,
    db: DatabaseSession,
) -> AssessmentDeleteResult:
    return AssessmentDeleteResult(
        storage_cleanup_complete=delete_assessment(db, user, assessment_id),
    )


@router.get("/{assessment_id}/assets/{asset_id}/content")
def read_question_paper(
    assessment_id: int,
    asset_id: int,
    user: CurrentUser,
    db: DatabaseSession,
) -> Response:
    try:
        _, data, content_type = get_assessment_asset(
            db,
            user,
            assessment_id,
            asset_id,
        )
    except StorageError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/{assessment_id}/generate",
    response_model=AnswerSetRead,
    status_code=201,
)
def generate_answers(
    assessment_id: int,
    user: CurrentUser,
    db: DatabaseSession,
) -> AnswerSetRead:
    return generate_assessment_answers(db, user, assessment_id)


@router.put(
    "/{assessment_id}/answer-sets/{answer_set_id}",
    response_model=AnswerSetRead,
)
def edit_answers(
    assessment_id: int,
    answer_set_id: int,
    request: AnswerSetUpdate,
    user: CurrentUser,
    db: DatabaseSession,
) -> AnswerSetRead:
    return update_answer_set(
        db,
        user,
        assessment_id,
        answer_set_id,
        request,
    )


@router.delete(
    "/{assessment_id}/answer-sets/{answer_set_id}",
    status_code=204,
)
def remove_answers(
    assessment_id: int,
    answer_set_id: int,
    user: AdminUser,
    db: DatabaseSession,
) -> Response:
    delete_answer_set(db, user, assessment_id, answer_set_id)
    return Response(status_code=204)


@router.post(
    "/{assessment_id}/answer-sets/{answer_set_id}/review",
    response_model=AnswerSetRead,
)
def review_answers(
    assessment_id: int,
    answer_set_id: int,
    user: CurrentUser,
    db: DatabaseSession,
) -> AnswerSetRead:
    return mark_answer_set_reviewed(
        db,
        user,
        assessment_id,
        answer_set_id,
    )


@router.post(
    "/{assessment_id}/answer-sets/{answer_set_id}/publish",
    response_model=AnswerSetRead,
)
def publish_answers(
    assessment_id: int,
    answer_set_id: int,
    user: CurrentUser,
    db: DatabaseSession,
) -> AnswerSetRead:
    return publish_answer_set(
        db,
        user,
        assessment_id,
        answer_set_id,
    )
