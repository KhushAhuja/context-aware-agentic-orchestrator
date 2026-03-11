import uuid
import time
from dataclasses import dataclass, field
from pathlib import Path

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.constants import DocumentStatus
from src.db.models import Document
from src.ingestion.loader import DocumentLoader, LoadedDocument
from src.ingestion.chunker import ChunkingEngine
from src.vectorstore.embedder import get_embedder
from src.vectorstore.store import VectorStore

logger = structlog.get_logger(__name__)


@dataclass
class IngestionResult:
    document_id: uuid.UUID
    filename: str
    chunk_count: int
    total_tokens: int
    embedding_tokens_used: int
    processing_time_ms: int
    status: str
    error: str | None = None


@dataclass
class BatchIngestionResult:
    results: list[IngestionResult] = field(default_factory=list)
    total_documents: int = 0
    successful: int = 0
    failed: int = 0
    total_chunks: int = 0


class IngestionPipeline:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._loader = DocumentLoader()
        self._chunker = ChunkingEngine()
        self._embedder = get_embedder()
        self._store = VectorStore(session)

    async def _check_duplicate(self, content_hash: str) -> Document | None:
        result = await self._session.execute(
            select(Document).where(Document.content_hash == content_hash)
        )
        return result.scalar_one_or_none()

    async def _create_document_record(self, loaded: LoadedDocument) -> Document:
        doc = Document(
            filename=loaded.filename,
            file_type=loaded.file_type,
            file_size_bytes=loaded.file_size_bytes,
            content_hash=loaded.content_hash,
            status=DocumentStatus.PROCESSING,
            metadata_=loaded.metadata,
        )
        self._session.add(doc)
        await self._session.flush()
        return doc

    async def ingest_document(
        self,
        loaded: LoadedDocument,
        chunking_method: str = "recursive",
    ) -> IngestionResult:
        start_time = time.monotonic()

        existing = await self._check_duplicate(loaded.content_hash)
        if existing:
            return IngestionResult(
                document_id=existing.id,
                filename=loaded.filename,
                chunk_count=existing.chunk_count,
                total_tokens=0,
                embedding_tokens_used=0,
                processing_time_ms=int((time.monotonic() - start_time) * 1000),
                status="duplicate",
            )

        doc = await self._create_document_record(loaded)

        try:
            chunks = self._chunker.chunk(
                loaded.content,
                method=chunking_method,
                metadata={"document_id": str(doc.id), "filename": loaded.filename},
            )

            if not chunks:
                doc.status = DocumentStatus.FAILED
                return IngestionResult(
                    document_id=doc.id,
                    filename=loaded.filename,
                    chunk_count=0,
                    total_tokens=0,
                    embedding_tokens_used=0,
                    processing_time_ms=int((time.monotonic() - start_time) * 1000),
                    status="failed",
                    error="No chunks generated from document",
                )

            contents = [c.content for c in chunks]
            embedding_result = await self._embedder.embed_texts(contents)

            token_counts = [c.token_count for c in chunks]
            start_chars = [c.start_char for c in chunks]
            end_chars = [c.end_char for c in chunks]
            metadata_list = [c.metadata for c in chunks]

            await self._store.upsert_chunks(
                document_id=doc.id,
                contents=contents,
                embeddings=embedding_result.embeddings,
                token_counts=token_counts,
                start_chars=start_chars,
                end_chars=end_chars,
                metadata_list=metadata_list,
            )

            doc.chunk_count = len(chunks)
            doc.status = DocumentStatus.COMPLETED
            await self._session.flush()

            processing_time = int((time.monotonic() - start_time) * 1000)

            logger.info(
                "document_ingested",
                document_id=str(doc.id),
                filename=loaded.filename,
                chunks=len(chunks),
                tokens=sum(token_counts),
                embedding_tokens=embedding_result.token_count,
                time_ms=processing_time,
            )

            return IngestionResult(
                document_id=doc.id,
                filename=loaded.filename,
                chunk_count=len(chunks),
                total_tokens=sum(token_counts),
                embedding_tokens_used=embedding_result.token_count,
                processing_time_ms=processing_time,
                status="completed",
            )

        except Exception as e:
            doc.status = DocumentStatus.FAILED
            await self._session.flush()
            logger.error("ingestion_failed", filename=loaded.filename, error=str(e))

            return IngestionResult(
                document_id=doc.id,
                filename=loaded.filename,
                chunk_count=0,
                total_tokens=0,
                embedding_tokens_used=0,
                processing_time_ms=int((time.monotonic() - start_time) * 1000),
                status="failed",
                error=str(e),
            )

    async def ingest_file(self, path: Path, chunking_method: str = "recursive") -> IngestionResult:
        loaded = self._loader.load(path)
        return await self.ingest_document(loaded, chunking_method)

    async def ingest_directory(
        self,
        directory: Path,
        chunking_method: str = "recursive",
    ) -> BatchIngestionResult:
        from src.config.constants import SUPPORTED_FILE_EXTENSIONS

        if not directory.is_dir():
            raise ValueError(f"Not a directory: {directory}")

        files = [
            f for f in directory.rglob("*")
            if f.is_file() and f.suffix.lower() in SUPPORTED_FILE_EXTENSIONS
        ]

        batch_result = BatchIngestionResult(total_documents=len(files))

        for file_path in sorted(files):
            result = await self.ingest_file(file_path, chunking_method)
            batch_result.results.append(result)
            if result.status in ("completed", "duplicate"):
                batch_result.successful += 1
            else:
                batch_result.failed += 1
            batch_result.total_chunks += result.chunk_count

        return batch_result
