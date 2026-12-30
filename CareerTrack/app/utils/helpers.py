import re
from pathlib import Path
from sqlalchemy.orm import Session
from app.models.activity import ActivityLog
from app.models.calendar import Notification


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", value.lower())).strip()


def log_activity(
    db: Session,
    action: str,
    entity_type: str,
    summary: str,
    entity_id: int | None = None,
    details: str | None = None,
) -> None:
    db.add(
        ActivityLog(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            summary=summary[:500],
            details=details,
        )
    )


def create_notification(
    db: Session,
    title: str,
    message: str,
    category: str = "info",
    link_url: str | None = None,
) -> None:
    db.add(
        Notification(
            title=title[:255],
            message=message,
            category=category,
            link_url=link_url,
        )
    )


ALLOWED_RESUME_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_RESUME_MIMES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def validate_resume_file(filename: str, content_type: str | None, data: bytes, max_bytes: int) -> tuple[bool, str]:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_RESUME_EXTENSIONS:
        return False, "Only PDF and DOCX files are allowed."
    if len(data) == 0:
        return False, "Uploaded file is empty."
    if len(data) > max_bytes:
        return False, f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
    if content_type and content_type not in ALLOWED_RESUME_MIMES and content_type != "application/octet-stream":
        return False, "Invalid file content type."
    # Check magic bytes
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        return False, "Invalid PDF file signature."
    if ext == ".docx" and not data.startswith(b"PK\x03\x04"):
        return False, "Invalid DOCX file signature."
    return True, ""
