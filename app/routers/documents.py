from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import require_manager
from app.models import Document
from app.schemas import DocumentOut
from app.services import rag

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: str = Depends(require_manager),
) -> Document:
    filename = Path(file.filename or "policy.pdf").name
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files can be uploaded.")
    if file.content_type not in {"application/pdf", "application/octet-stream", None}:
        raise HTTPException(status_code=400, detail="Uploaded file must be a PDF.")

    content = file.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="PDF must be 25 MB or smaller.")

    settings.prepare_directories()
    stored_path = settings.upload_dir / f"{uuid4().hex}.pdf"
    stored_path.write_bytes(content)

    document = Document(filename=filename, stored_path=str(stored_path), chunk_count=0)
    db.add(document)
    db.flush()
    try:
        chunk_count = rag.ingest_pdf(stored_path, document.id, filename)
    except ValueError as exc:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to index PDF: {exc}") from exc

    document.chunk_count = chunk_count
    db.commit()
    db.refresh(document)
    return document


@router.get("", response_model=list[DocumentOut])
def list_documents(
    db: Session = Depends(get_db), _: str = Depends(require_manager)
) -> list[Document]:
    return list(db.scalars(select(Document).order_by(Document.uploaded_at.desc())))


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int, db: Session = Depends(get_db), _: str = Depends(require_manager)
) -> Response:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    rag.delete_document_chunks(document.id)
    Path(document.stored_path).unlink(missing_ok=True)
    db.delete(document)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
