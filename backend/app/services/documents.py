import hashlib
import re
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ValidationFailed
from app.db.session import SessionLocal
from app.models.platform import Chunk, Document
from app.services import audit, classify, extraction
from app.services.scope import get_scoped
from app.services.storage import get_store

ALLOWED_EXT = {"pdf", "docx", "xlsx", "csv", "txt", "png", "jpg", "jpeg", "webp", "gif", "bmp"}
MIME_BY_EXT = {
    "pdf": {"application/pdf"},
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    "xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    "csv": {"text/csv", "application/csv", "application/vnd.ms-excel", "text/plain"},
    "txt": {"text/plain"},
    "png": {"image/png"},
    "jpg": {"image/jpeg"},
    "jpeg": {"image/jpeg"},
    "webp": {"image/webp"},
    "gif": {"image/gif"},
    "bmp": {"image/bmp", "image/x-ms-bmp"},
}
MAGIC = {"pdf": b"%PDF", "docx": b"PK", "xlsx": b"PK", "png": b"\x89PNG", "jpg": b"\xff\xd8", "jpeg": b"\xff\xd8"}


def safe_filename(name: str) -> str:
    base = Path(name.replace("\\", "/")).name.strip()
    base = re.sub(r"[^\w.\- ()]", "_", base)[:200]
    if not base or base.startswith("."):
        raise ValidationFailed("Invalid file name")
    return base


def validate_upload(filename: str, content_type: str | None, data: bytes) -> tuple[str, str]:
    name = safe_filename(filename)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXT:
        raise ValidationFailed(f"File type .{ext or '?'} is not allowed", details={"allowed": sorted(ALLOWED_EXT)})
    if len(data) == 0:
        raise ValidationFailed("File is empty")
    if len(data) > get_settings().max_upload_mb * 1024 * 1024:
        raise ValidationFailed(f"File exceeds {get_settings().max_upload_mb} MB limit")
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype and ctype != "application/octet-stream" and ctype not in MIME_BY_EXT[ext]:
        raise ValidationFailed(f"Content type {ctype} does not match .{ext}")
    magic = MAGIC.get(ext)
    if magic and not data.startswith(magic):
        raise ValidationFailed(f"File content does not look like a valid .{ext}")
    return name, ext


def create_document(db: Session, *, tenant_id: str, user_id: str, workspace: str, filename: str, content_type: str | None, data: bytes) -> Document:
    name, ext = validate_upload(filename, content_type, data)
    stored = get_store().put(tenant_id, data, f".{ext}")
    doc = Document(
        tenant_id=tenant_id, workspace=workspace, filename=name, stored_name=stored,
        mime_type=content_type or "application/octet-stream", size_bytes=len(data),
        checksum=hashlib.sha256(data).hexdigest(), uploader_id=user_id, status="pending",
    )
    db.add(doc)
    db.flush()
    audit.record(db, tenant_id=tenant_id, user_id=user_id, action="document.uploaded", entity_type="document", entity_id=doc.id, detail={"filename": name, "workspace": workspace, "size": len(data)})
    return doc


def process_document(document_id: str, tenant_id: str) -> None:
    """Runs in a background task with its own session. Sets 'failed' with a reason; never fakes success."""
    db = SessionLocal()
    try:
        doc = get_scoped(db, Document, document_id, tenant_id)
        doc.status, doc.error = "processing", None
        doc.attempts += 1
        db.commit()
        try:
            path = get_store().path(tenant_id, doc.stored_name)
            ext = doc.filename.rsplit(".", 1)[-1]
            segments = extraction.chunk_segments(extraction.extract(path, ext))
            if not segments:
                raise extraction.ExtractionError("No text could be extracted")
            db.execute(delete(Chunk).where(Chunk.document_id == doc.id, Chunk.tenant_id == tenant_id))
            for i, seg in enumerate(segments):
                db.add(Chunk(tenant_id=tenant_id, document_id=doc.id, workspace=doc.workspace, ordinal=i, source_id=f"{doc.id}:{i}", page=seg.page, section=seg.section, text=seg.text))
            doc.page_count = max((s.page or 1) for s in segments)
            doc.doc_type = classify.classify_text(doc.filename, " ".join(s.text for s in segments[:6]))
            doc.status = "ready"
        except extraction.ExtractionError as exc:
            doc.status, doc.error = "failed", str(exc)[:500]
        except Exception as exc:  # unexpected: record a safe message, keep details in logs only
            import logging

            logging.getLogger(__name__).exception("document processing crashed")
            doc.status, doc.error = "failed", f"Unexpected error ({type(exc).__name__})"
        audit.record(db, tenant_id=tenant_id, action=f"document.{doc.status}", entity_type="document", entity_id=doc.id)
        db.commit()
    finally:
        db.close()


def delete_document(db: Session, tenant_id: str, user_id: str, document_id: str) -> None:
    doc = get_scoped(db, Document, document_id, tenant_id)
    db.execute(delete(Chunk).where(Chunk.document_id == doc.id, Chunk.tenant_id == tenant_id))
    get_store().delete(tenant_id, doc.stored_name)
    db.delete(doc)
    audit.record(db, tenant_id=tenant_id, user_id=user_id, action="document.deleted", entity_type="document", entity_id=document_id)


def document_text(db: Session, tenant_id: str, document_id: str) -> list[Chunk]:
    return list(db.scalars(select(Chunk).where(Chunk.tenant_id == tenant_id, Chunk.document_id == document_id).order_by(Chunk.ordinal)))
