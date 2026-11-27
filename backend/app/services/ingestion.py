"""Synchronous rendering helpers for uploaded PDFs and images."""

from dataclasses import dataclass
from io import BytesIO

import pymupdf
from PIL import Image, ImageOps, UnidentifiedImageError


@dataclass(frozen=True, slots=True)
class RenderedPage:
    """A standardized PNG page and its pixel dimensions."""

    page_number: int
    png_bytes: bytes
    width: int
    height: int


PDF_DPI = 150
MAX_PDF_PAGES = 50
IMAGE_MIME_TYPES = frozenset({"image/png", "image/jpeg", "image/webp"})


def normalize_to_pages(file_bytes: bytes, mime_type: str) -> list[RenderedPage]:
    """Render a supported file as one or more standardized PNG pages."""

    if mime_type == "application/pdf":
        return _render_pdf(file_bytes)
    if mime_type in IMAGE_MIME_TYPES:
        return [_render_image(file_bytes)]
    raise ValueError(f"Unsupported MIME type: {mime_type}")


def _render_pdf(file_bytes: bytes) -> list[RenderedPage]:
    """Render each PDF page at 150 DPI and reject invalid page counts."""

    try:
        document = pymupdf.open(stream=file_bytes, filetype="pdf")
    except pymupdf.FileDataError as error:
        raise ValueError("The uploaded file is not a valid PDF.") from error

    with document:
        page_count = document.page_count
        if not 1 <= page_count <= MAX_PDF_PAGES:
            raise ValueError(
                f"PDFs must contain between 1 and {MAX_PDF_PAGES} pages."
            )
        if document.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported.")

        rendered_pages: list[RenderedPage] = []
        for page_number, page in enumerate(document, start=1):
            pixmap = page.get_pixmap(dpi=PDF_DPI, alpha=False)
            rendered_pages.append(
                RenderedPage(
                    page_number=page_number,
                    png_bytes=pixmap.tobytes("png"),
                    width=pixmap.width,
                    height=pixmap.height,
                )
            )
        return rendered_pages


def _render_image(file_bytes: bytes) -> RenderedPage:
    """Orient an image from its EXIF metadata and encode an opaque PNG."""

    try:
        with Image.open(BytesIO(file_bytes)) as source_image:
            oriented_image = ImageOps.exif_transpose(source_image)
            rgb_image = oriented_image.convert("RGB")
            width, height = rgb_image.size
            try:
                with BytesIO() as output:
                    rgb_image.save(output, format="PNG", dpi=(PDF_DPI, PDF_DPI))
                    png_bytes = output.getvalue()
            finally:
                rgb_image.close()
                if oriented_image is not source_image:
                    oriented_image.close()
    except (
        Image.DecompressionBombError,
        OSError,
        UnidentifiedImageError,
        ValueError,
    ) as error:
        raise ValueError("The uploaded file is not a valid supported image.") from error

    return RenderedPage(
        page_number=1,
        png_bytes=png_bytes,
        width=width,
        height=height,
    )
