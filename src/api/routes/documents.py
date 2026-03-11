import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db
from src.api.schemas import DocumentUploadResponse, DocumentListResponse, DocumentListItem
from src.db.models import Document, DocumentChunk
from src.ingestion.loader import DocumentLoader, DocumentLoadError
from src.ingestion.pipeline import IngestionPipeline

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    chunking_method: str = "recursive",
    db: AsyncSession = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required")

    file_ext = Path(file.filename).suffix.lower()
    if not file_ext:
        raise HTTPException(status_code=400, detail="File must have an extension")

    try:
        content = await file.read()
        loader = DocumentLoader()
        loaded = loader.load_from_bytes(
            content=content,
            filename=file.filename,
            file_type=file_ext.lstrip("."),
        )
    except DocumentLoadError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if loaded.is_empty:
        raise HTTPException(status_code=400, detail="Document content is empty")

    pipeline = IngestionPipeline(db)
    result = await pipeline.ingest_document(loaded, chunking_method)

    if result.status == "failed":
        raise HTTPException(status_code=500, detail=result.error or "Ingestion failed")

    return DocumentUploadResponse(
        document_id=str(result.document_id),
        filename=result.filename,
        chunk_count=result.chunk_count,
        total_tokens=result.total_tokens,
        embedding_tokens_used=result.embedding_tokens_used,
        processing_time_ms=result.processing_time_ms,
        status=result.status,
    )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    total_result = await db.execute(select(func.count(Document.id)))
    total = total_result.scalar() or 0

    result = await db.execute(
        select(Document)
        .order_by(Document.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    documents = result.scalars().all()

    return DocumentListResponse(
        documents=[
            DocumentListItem(
                id=str(doc.id),
                filename=doc.filename,
                file_type=doc.file_type,
                file_size_bytes=doc.file_size_bytes,
                chunk_count=doc.chunk_count,
                status=doc.status,
                created_at=doc.created_at,
            )
            for doc in documents
        ],
        total=total,
    )


@router.delete("/{document_id}")
async def delete_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
):
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid document ID format")

    result = await db.execute(select(Document).where(Document.id == doc_uuid))
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc_uuid))
    await db.execute(delete(Document).where(Document.id == doc_uuid))

    return {"status": "deleted", "document_id": document_id}
