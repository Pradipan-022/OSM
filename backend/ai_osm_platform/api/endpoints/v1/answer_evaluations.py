from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status

from ai_osm_platform.api.dependencies import AdminUser
from ai_osm_platform.core.config import (
    MAX_CONTEXT_TEXT_CHARS,
    MAX_PDF_PAGES,
    MAX_UPLOAD_BYTES,
)
from ai_osm_platform.db.session import DatabaseSession
from ai_osm_platform.schemas.answer_evaluations import (
    AnswerEvaluationRead,
    AnswerEvaluationSummary,
    PageExtractionResponse,
)
from ai_osm_platform.services.answer_evaluations import (
    approve_answer_evaluation,
    get_answer_evaluation,
    list_answer_evaluations,
    read_answer_evaluation_pdf,
)
from ai_osm_platform.services.documents import DocumentValidationError, prepare_upload
from ai_osm_platform.services.gemini_extraction import (
    GeminiConfigurationError,
    GeminiExtractionError,
    GeminiServiceUnavailableError,
    extract_page_texts as extract_page_texts_with_google,
)
from ai_osm_platform.services.groq_extraction import (
    MAX_IMAGES_PER_REQUEST,
    GroqConfigurationError,
    GroqExtractionError,
    GroqServiceUnavailableError,
    extract_page_texts,
)
from ai_osm_platform.services.minio_storage import StorageError

router = APIRouter()


@router.get("", response_model=list[AnswerEvaluationSummary])
def read_answer_evaluations(
    _: AdminUser,
    db: DatabaseSession,
) -> list[AnswerEvaluationSummary]:
    return list_answer_evaluations(db)


@router.post("/extract", response_model=PageExtractionResponse)
def extract_answers_from_pages(
    _: AdminUser,
    page_numbers: Annotated[list[int], Form()],
    page_images: Annotated[list[UploadFile], File()],
    provider: Annotated[Literal["google", "groq"], Form()] = "groq",
) -> PageExtractionResponse:
    if not 1 <= len(page_images) <= MAX_IMAGES_PER_REQUEST:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Send between 1 and {MAX_IMAGES_PER_REQUEST} page images at a time.",
        )
    if len(page_numbers) != len(page_images) or len(set(page_numbers)) != len(page_numbers):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide one unique page number for each page image.",
        )
    if any(page < 1 or page > MAX_PDF_PAGES for page in page_numbers):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Page numbers must be between 1 and {MAX_PDF_PAGES}.",
        )

    total_bytes = 0
    pages: list[tuple[int, bytes, str]] = []
    for page_number, upload in zip(page_numbers, page_images, strict=True):
        content_type = upload.content_type or ""
        if content_type not in {"image/jpeg", "image/png"}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Page images must be JPEG or PNG.",
            )
        data = upload.file.read(MAX_UPLOAD_BYTES + 1)
        total_bytes += len(data)
        if len(data) > MAX_UPLOAD_BYTES or total_bytes > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="The page-image batch exceeds the upload-size limit.",
            )
        if content_type == "image/jpeg" and not data.startswith(b"\xff\xd8\xff"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="A page image is not a valid JPEG.",
            )
        if content_type == "image/png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="A page image is not a valid PNG.",
            )
        pages.append((page_number, data, content_type))

    extract = (
        extract_page_texts_with_google if provider == "google" else extract_page_texts
    )
    try:
        return extract(pages)
    except (GroqConfigurationError, GeminiConfigurationError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except (GroqServiceUnavailableError, GeminiServiceUnavailableError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except (GroqExtractionError, GeminiExtractionError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error


@router.post("", response_model=AnswerEvaluationRead, status_code=201)
def approve_answer_extraction(
    user: AdminUser,
    db: DatabaseSession,
    pdf: Annotated[UploadFile, File()],
    extracted_text: Annotated[str, Form(max_length=MAX_CONTEXT_TEXT_CHARS)],
) -> AnswerEvaluationRead:
    if Path(pdf.filename or "").suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Upload a PDF answer script.",
        )
    data = pdf.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The answer-script PDF exceeds the upload-size limit.",
        )
    try:
        prepared = prepare_upload(pdf.filename or "", data, "question_paper")
    except DocumentValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    try:
        return approve_answer_evaluation(db, user, prepared, extracted_text)
    except StorageError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error


@router.get("/{evaluation_id}", response_model=AnswerEvaluationRead)
def read_answer_evaluation(
    evaluation_id: int,
    _: AdminUser,
    db: DatabaseSession,
) -> AnswerEvaluationRead:
    return get_answer_evaluation(db, evaluation_id)


@router.get("/{evaluation_id}/content")
def read_answer_evaluation_content(
    evaluation_id: int,
    _: AdminUser,
    db: DatabaseSession,
) -> Response:
    try:
        evaluation, data = read_answer_evaluation_pdf(db, evaluation_id)
    except StorageError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    return Response(
        content=data,
        media_type=evaluation.content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
