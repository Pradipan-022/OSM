import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Literal
from zipfile import BadZipFile, ZipFile

from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError

from ai_osm_platform.core.config import (
    MAX_CONTEXT_TEXT_CHARS,
    MAX_PDF_PAGES,
    MAX_UPLOAD_BYTES,
    OFFICE_CONVERTER,
)


class DocumentValidationError(Exception):
    pass


@dataclass(frozen=True)
class PreparedUpload:
    filename: str
    content_type: str
    data: bytes
    preview_data: bytes | None
    preview_content_type: str | None


def _safe_filename(filename: str) -> str:
    safe_name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not safe_name or len(safe_name) > 255 or "\x00" in safe_name:
        raise DocumentValidationError("Provide a valid filename of at most 255 characters.")
    return safe_name


def _validate_pdf(data: bytes) -> None:
    try:
        reader = PdfReader(BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise DocumentValidationError("Encrypted PDFs are not supported.")
        page_count = len(reader.pages)
    except (FileNotDecryptedError, PdfReadError, ValueError) as error:
        raise DocumentValidationError("The PDF could not be read.") from error
    if page_count < 1:
        raise DocumentValidationError("The PDF must contain at least one page.")
    if page_count > MAX_PDF_PAGES:
        raise DocumentValidationError(
            f"PDFs are limited to {MAX_PDF_PAGES} pages."
        )


def _validate_docx(data: bytes) -> None:
    try:
        with ZipFile(BytesIO(data)) as archive:
            names = set(archive.namelist())
            total_uncompressed_size = sum(item.file_size for item in archive.infolist())
    except BadZipFile as error:
        raise DocumentValidationError("The DOCX file is invalid.") from error
    if "[Content_Types].xml" not in names or "word/document.xml" not in names:
        raise DocumentValidationError("The uploaded file is not a valid DOCX document.")
    if total_uncompressed_size > 100 * 1024 * 1024:
        raise DocumentValidationError("The uncompressed DOCX content exceeds 100 MB.")


def _convert_docx_to_pdf(data: bytes) -> bytes:
    converter = shutil.which(OFFICE_CONVERTER)
    if converter is None:
        raise DocumentValidationError(
            "DOCX preview requires LibreOffice. Install it or upload a PDF instead."
        )

    with tempfile.TemporaryDirectory(prefix="osm-docx-") as directory_name:
        directory = Path(directory_name)
        source = directory / "source.docx"
        source.write_bytes(data)
        profile = directory / "libreoffice-profile"
        command = [
            converter,
            "--headless",
            "--nologo",
            "--nodefault",
            "--nolockcheck",
            f"-env:UserInstallation={profile.as_uri()}",
            "--convert-to",
            "pdf:writer_pdf_Export",
            "--outdir",
            str(directory),
            str(source),
        ]
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                timeout=60,
            )
        except subprocess.TimeoutExpired as error:
            raise DocumentValidationError("DOCX conversion took too long.") from error
        except OSError as error:
            raise DocumentValidationError("DOCX conversion could not be started.") from error

        converted = directory / "source.pdf"
        if result.returncode != 0 or not converted.is_file():
            raise DocumentValidationError("DOCX could not be converted to a PDF preview.")
        pdf_data = converted.read_bytes()
        if len(pdf_data) > MAX_UPLOAD_BYTES:
            raise DocumentValidationError(
                "The converted DOCX preview exceeds the configured file-size limit."
            )
        _validate_pdf(pdf_data)
        return pdf_data


def prepare_upload(
    filename: str,
    data: bytes,
    role: Literal["question_paper", "context"],
) -> PreparedUpload:
    safe_name = _safe_filename(filename)
    if not data:
        raise DocumentValidationError("The uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        max_megabytes = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise DocumentValidationError(
            f"Each file is limited to {max_megabytes} MB."
        )

    extension = Path(safe_name).suffix.lower()
    if extension == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise DocumentValidationError("The uploaded PDF signature is invalid.")
        _validate_pdf(data)
        return PreparedUpload(safe_name, "application/pdf", data, None, "application/pdf")

    if extension in {".png", ".jpg", ".jpeg"}:
        if extension == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise DocumentValidationError("The uploaded PNG signature is invalid.")
        if extension in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8\xff"):
            raise DocumentValidationError("The uploaded JPEG signature is invalid.")
        content_type = "image/png" if extension == ".png" else "image/jpeg"
        return PreparedUpload(safe_name, content_type, data, None, content_type)

    if extension == ".docx":
        _validate_docx(data)
        preview = _convert_docx_to_pdf(data)
        return PreparedUpload(
            safe_name,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            data,
            preview,
            "application/pdf",
        )

    if extension == ".txt" and role == "context":
        try:
            decoded = data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise DocumentValidationError("Text context files must use UTF-8 encoding.") from error
        if "\x00" in decoded:
            raise DocumentValidationError("Text context files must contain plain text.")
        if len(decoded) > MAX_CONTEXT_TEXT_CHARS:
            raise DocumentValidationError(
                f"Text context files are limited to {MAX_CONTEXT_TEXT_CHARS} characters."
            )
        return PreparedUpload(safe_name, "text/plain", data, None, None)

    if role == "question_paper":
        raise DocumentValidationError(
            "Question papers must be PDF, PNG, JPEG, or DOCX files."
        )
    raise DocumentValidationError(
        "Context files must be PDF, PNG, JPEG, DOCX, or UTF-8 TXT files."
    )
