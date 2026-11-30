"""Document upload, retrieval, and deletion endpoints."""

import asyncio
import logging
import re
from pathlib import PurePosixPath
from typing import Literal
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..config import settings
from ..database import get_db
from ..models import Document, DocumentPage, ExtractionBlock
from ..schemas import (
    BlockOut,
    DocumentDetailOut,
    DocumentSummaryOut,
    PageOut,
)
from ..services.extractor import extract_page_blocks, store_sketch_crop
from ..services.ingestion import normalize_to_pages
from ..services.storage import MinioStorageService


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/documents", tags=["documents"])

MAX_UPLOAD_BYTES = 30 * 1024 * 1024
ALLOWED_MIME_TYPES = frozenset(
    {"application/pdf", "image/png", "image/jpeg", "image/webp"}
)


def get_storage_service(request: Request) -> MinioStorageService:
    """Get the application-scoped MinIO service."""

    return request.app.state.storage_service


def _sanitize_filename(filename: str | None) -> str:
    """Reduce an upload filename to a safe, portable basename."""

    basename = PurePosixPath((filename or "").replace("\\", "/")).name
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", basename).strip("._")
    return (sanitized or "upload")[:255]


async def _presigned_url(storage: MinioStorageService, key: str) -> str:
    """Generate an object URL without blocking the async request loop."""

    return await asyncio.to_thread(
        storage.get_presigned_url,
        key,
        settings.PRESIGNED_URL_EXPIRY,
    )


async def _page_detail_out(
    page: DocumentPage,
    storage: MinioStorageService,
) -> PageOut:
    """Build a page response and sign its image and optional crop URLs."""

    ordered_blocks = sorted(page.blocks, key=lambda block: block.order_index)
    crop_keys = [
        block.crop_storage_key
        for block in ordered_blocks
        if block.crop_storage_key is not None
    ]
    urls = await asyncio.gather(
        _presigned_url(storage, page.image_storage_key),
        *(_presigned_url(storage, key) for key in crop_keys),
    )
    crop_urls = iter(urls[1:])
    blocks = [
        BlockOut(
            id=block.id,
            order_index=block.order_index,
            block_type=block.block_type,
            bbox=block.bbox,
            markdown_content=block.markdown_content,
            crop_url=next(crop_urls) if block.crop_storage_key is not None else None,
        )
        for block in ordered_blocks
    ]
    return PageOut(
        id=page.id,
        page_number=page.page_number,
        width=page.width,
        height=page.height,
        image_url=urls[0],
        blocks=blocks,
    )


async def _document_detail_out(
    document: Document,
    storage: MinioStorageService,
) -> DocumentDetailOut:
    """Build a document response with fresh page and crop URLs."""

    pages = await asyncio.gather(
        *(
            _page_detail_out(page, storage)
            for page in sorted(document.pages, key=lambda item: item.page_number)
        )
    )
    return DocumentDetailOut(
        id=document.id,
        filename=document.filename,
        mime_type=document.mime_type,
        file_size_bytes=document.file_size_bytes,
        page_count=document.page_count,
        status=document.status,
        created_at=document.created_at,
        pages=list(pages),
    )


async def _ensure_sketch_crops(
    document: Document,
    db: AsyncSession,
    storage: MinioStorageService,
) -> None:
    """Create missing stored crops for sketches detected by an earlier extraction."""

    page_images: dict[str, bytes] = {}
    updated = False
    for page in document.pages:
        for block in page.blocks:
            if block.block_type == "diag" and not block.markdown_content.strip():
                block.block_type = "sketch"
                block.markdown_content = ""
                updated = True
            if block.block_type != "sketch" or block.crop_storage_key is not None:
                continue
            if page.image_storage_key not in page_images:
                page_images[page.image_storage_key] = await asyncio.to_thread(
                    storage.download_bytes,
                    page.image_storage_key,
                )
            block.crop_storage_key = await store_sketch_crop(
                png_bytes=page_images[page.image_storage_key],
                bbox=block.bbox,
                doc_id=document.id,
                page_number=page.page_number,
                block_index=block.order_index,
                storage=storage,
            )
            updated = True
    if updated:
        await db.commit()


@router.post(
    "/upload",
    response_model=DocumentDetailOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile,
    db: AsyncSession = Depends(get_db),
    storage: MinioStorageService = Depends(get_storage_service),
) -> DocumentDetailOut:
    """Validate, render, store, and register an uploaded answer sheet."""

    mime_type = (file.content_type or "").split(";", maxsplit=1)[0].strip().lower()
    if mime_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a PDF, PNG, JPEG, or WEBP file.",
        )

    file_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="The upload exceeds the 30 MB file size limit.",
        )

    safe_filename = _sanitize_filename(file.filename)
    doc_id = str(uuid4())
    raw_storage_key = storage.raw_key(doc_id, safe_filename)

    try:
        try:
            rendered_pages = await asyncio.to_thread(
                normalize_to_pages,
                file_bytes,
                mime_type,
            )
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(error),
            ) from error

        await asyncio.to_thread(
            storage.upload_bytes,
            raw_storage_key,
            file_bytes,
            mime_type,
        )
        pages: list[DocumentPage] = []
        for rendered_page in rendered_pages:
            page_storage_key = storage.page_key(doc_id, rendered_page.page_number)
            await asyncio.to_thread(
                storage.upload_bytes,
                page_storage_key,
                rendered_page.png_bytes,
                "image/png",
            )
            pages.append(
                DocumentPage(
                    page_number=rendered_page.page_number,
                    image_storage_key=page_storage_key,
                    width=rendered_page.width,
                    height=rendered_page.height,
                    blocks=[],
                )
            )

        document = Document(
            id=doc_id,
            filename=safe_filename,
            mime_type=mime_type,
            file_size_bytes=len(file_bytes),
            raw_storage_key=raw_storage_key,
            page_count=len(rendered_pages),
            pages=pages,
        )
        db.add(document)
        await db.flush()
        response = await _document_detail_out(document, storage)
        await db.commit()
        return response
    except Exception:
        try:
            await db.rollback()
        except Exception:
            logger.exception("Failed to roll back document upload %s", doc_id)
        try:
            await asyncio.to_thread(storage.delete_document_folder, doc_id)
        except Exception:
            logger.exception("Failed to clean up document upload %s", doc_id)
        raise


@router.get("", response_model=list[DocumentSummaryOut])
async def list_documents(
    db: AsyncSession = Depends(get_db),
) -> list[DocumentSummaryOut]:
    """Return document summaries from newest to oldest."""

    result = await db.execute(select(Document).order_by(Document.created_at.desc()))
    return list(result.scalars().all())


@router.get("/{doc_id}", response_model=DocumentDetailOut)
async def get_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    storage: MinioStorageService = Depends(get_storage_service),
) -> DocumentDetailOut:
    """Return a document with its pages and freshly signed image URLs."""

    statement = (
        select(Document)
        .where(Document.id == doc_id)
        .options(selectinload(Document.pages).selectinload(DocumentPage.blocks))
    )
    result = await db.execute(statement)
    document = result.scalar_one_or_none()
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    await _ensure_sketch_crops(document, db, storage)
    return await _document_detail_out(document, storage)


@router.post("/{doc_id}/extract", response_model=DocumentDetailOut)
async def extract_document(
    doc_id: str,
    page_number: int | None = Query(default=None, ge=1),
    provider: Literal["gemini", "groq"] | None = None,
    db: AsyncSession = Depends(get_db),
    storage: MinioStorageService = Depends(get_storage_service),
) -> DocumentDetailOut:
    """Extract one or all pages and return fresh page and crop URLs."""

    statement = (
        select(Document)
        .where(Document.id == doc_id)
        .options(selectinload(Document.pages).selectinload(DocumentPage.blocks))
    )
    result = await db.execute(statement)
    document = result.scalar_one_or_none()
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    target_pages = sorted(
        (
            page
            for page in document.pages
            if page_number is None or page.page_number == page_number
        ),
        key=lambda page: page.page_number,
    )
    if not target_pages:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Page {page_number} was not found in this document.",
        )

    document.status = "extracting"
    await db.commit()
    semaphore = asyncio.Semaphore(settings.LLM_MAX_CONCURRENCY)

    async def extract_target_page(
        page: DocumentPage,
    ) -> tuple[DocumentPage, list[ExtractionBlock]]:
        async with semaphore:
            png_bytes = await asyncio.to_thread(
                storage.download_bytes,
                page.image_storage_key,
            )
            blocks = await extract_page_blocks(
                png_bytes=png_bytes,
                page_id=page.id,
                doc_id=document.id,
                page_number=page.page_number,
                storage=storage,
                provider_override=provider,
            )
        return page, blocks

    results = await asyncio.gather(
        *(extract_target_page(page) for page in target_pages),
        return_exceptions=True,
    )
    failures = [result for result in results if isinstance(result, BaseException)]
    if failures:
        for error in failures:
            if isinstance(error, asyncio.CancelledError):
                raise error
            logger.error(
                "Extraction failed for document %s (%s)",
                doc_id,
                type(error).__name__,
            )
        await db.rollback()
        document.status = "failed"
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Extraction failed for one or more pages using the configured providers.",
        )

    for result in results:
        if isinstance(result, BaseException):
            continue
        page, blocks = result
        page.blocks.clear()
        page.blocks.extend(blocks)
    document.status = "extracted"
    try:
        await db.commit()
    except Exception as error:
        await db.rollback()
        logger.error(
            "Could not save extraction for document %s (%s)",
            doc_id,
            type(error).__name__,
        )
        failed_document = await db.get(Document, doc_id)
        if failed_document is not None:
            failed_document.status = "failed"
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Extraction results could not be saved.",
        ) from error

    refreshed = await db.execute(
        select(Document)
        .where(Document.id == doc_id)
        .options(selectinload(Document.pages).selectinload(DocumentPage.blocks))
    )
    updated_document = refreshed.scalar_one()
    return await _document_detail_out(updated_document, storage)


@router.delete(
    "/{doc_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    storage: MinioStorageService = Depends(get_storage_service),
) -> Response:
    """Remove a document's stored objects and database records."""

    document = await db.get(Document, doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    await asyncio.to_thread(storage.delete_document_folder, doc_id)
    await db.delete(document)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
