from dataclasses import dataclass
import hashlib
from io import BytesIO
from pathlib import Path
import re
import uuid
import zipfile

import docx
import pymupdf
from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppException

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
PDF_CONTENT_TYPE = "application/pdf"
DOCX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass
class ExtractedResumeFile:
    """Validated file metadata and extracted plain text."""

    original_filename: str
    safe_filename: str
    file_format: str
    content_type: str
    file_bytes: bytes
    file_size_bytes: int
    file_sha256: str
    extracted_text: str


def sanitize_filename(filename: str | None) -> str:
    """Return a filesystem-safe filename preserving extension."""
    raw = Path(filename or "resume").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", raw).strip("._")
    if not cleaned:
        return "resume"
    return cleaned[:180]


def validate_resume_upload(filename: str | None, file_bytes: bytes) -> tuple[str, str]:
    """Validate extension, file size, and magic bytes/structure for PDF and DOCX."""
    settings = get_settings()
    if not filename:
        raise AppException(
            message="Please select a PDF or DOCX resume file to upload.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="missing_filename",
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppException(
            message="Unsupported file format. Only PDF (.pdf) and DOCX (.docx) files are allowed.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="unsupported_file_type",
        )

    if not file_bytes:
        raise AppException(
            message="The uploaded file is empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="empty_file",
        )

    if len(file_bytes) > settings.max_resume_file_size_bytes:
        raise AppException(
            message=f"File exceeds the maximum allowed size of {settings.max_resume_file_size_mb} MB.",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            code="file_too_large",
        )

    if ext == ".pdf":
        if not file_bytes.lstrip().startswith(b"%PDF"):
            raise AppException(
                message="Invalid PDF file: file signature does not match a valid PDF document.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="invalid_pdf_signature",
            )
        return "pdf", PDF_CONTENT_TYPE

    # Validate DOCX ZIP container and presence of word/document.xml
    try:
        with zipfile.ZipFile(BytesIO(file_bytes)) as archive:
            if "word/document.xml" not in archive.namelist():
                raise AppException(
                    message="Invalid DOCX file: missing Word document structure.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="invalid_docx_structure",
                )
    except zipfile.BadZipFile as exc:
        raise AppException(
            message="Invalid DOCX file: archive is corrupted or not a Word document.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_docx_signature",
        ) from exc

    return "docx", DOCX_CONTENT_TYPE


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract readable text from a PDF document using PyMuPDF."""
    try:
        with pymupdf.open(stream=file_bytes, filetype="pdf") as document:
            pages: list[str] = []
            for page in document:
                text = page.get_text("text")
                if text and text.strip():
                    pages.append(text.strip())
            combined = "\n\n".join(pages).strip()
    except Exception as exc:
        raise AppException(
            message="Unable to read the uploaded PDF document.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="pdf_extraction_failed",
        ) from exc

    if not combined:
        raise AppException(
            message="No extractable text was found in this PDF. Scanned image-only PDFs are not supported without OCR.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="empty_extracted_text",
        )

    return combined


def extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract readable text from paragraphs and tables in a DOCX document using python-docx."""
    try:
        document = docx.Document(BytesIO(file_bytes))
        blocks: list[str] = []

        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if text:
                blocks.append(text)

        for table in document.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_cells:
                    # Deduplicate merged cells appearing sequentially
                    deduped: list[str] = []
                    for cell_text in row_cells:
                        if not deduped or deduped[-1] != cell_text:
                            deduped.append(cell_text)
                    blocks.append(" | ".join(deduped))

        combined = "\n".join(blocks).strip()
    except Exception as exc:
        raise AppException(
            message="Unable to read the uploaded DOCX document.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="docx_extraction_failed",
        ) from exc

    if not combined:
        raise AppException(
            message="No extractable text was found in this DOCX document.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="empty_extracted_text",
        )

    return combined


def process_and_extract_resume(filename: str | None, file_bytes: bytes) -> ExtractedResumeFile:
    """Validate an uploaded resume and extract its text according to file format."""
    file_format, content_type = validate_resume_upload(filename, file_bytes)
    extracted_text = (
        extract_text_from_pdf(file_bytes)
        if file_format == "pdf"
        else extract_text_from_docx(file_bytes)
    )

    return ExtractedResumeFile(
        original_filename=Path(filename or f"resume.{file_format}").name,
        safe_filename=sanitize_filename(filename),
        file_format=file_format,
        content_type=content_type,
        file_bytes=file_bytes,
        file_size_bytes=len(file_bytes),
        file_sha256=hashlib.sha256(file_bytes).hexdigest(),
        extracted_text=extracted_text,
    )


def save_original_resume_file(
    user_id: uuid.UUID,
    version_id: uuid.UUID,
    safe_filename: str,
    file_bytes: bytes,
) -> str:
    """Persist the original uploaded document and return its storage-relative path."""
    settings = get_settings()
    base_dir = settings.resolved_resume_storage_dir
    user_dir = base_dir / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)

    target_name = f"{version_id}_{safe_filename}"
    target_path = (user_dir / target_name).resolve()
    if base_dir.resolve() not in target_path.parents:
        raise AppException(
            message="Invalid storage path resolved for uploaded file.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_storage_path",
        )

    target_path.write_bytes(file_bytes)
    return f"{user_id}/{target_name}"


def resolve_stored_resume_path(relative_storage_path: str) -> Path:
    """Resolve and verify a stored resume file path inside the storage root."""
    settings = get_settings()
    base_dir = settings.resolved_resume_storage_dir.resolve()
    target = (base_dir / relative_storage_path).resolve()
    if base_dir not in target.parents or not target.is_file():
        raise AppException(
            message="Original resume file could not be found on disk.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="resume_file_not_found",
        )
    return target
