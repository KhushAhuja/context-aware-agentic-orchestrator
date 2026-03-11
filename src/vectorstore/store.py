import uuid
from dataclasses import dataclass, field

import numpy as np
from sqlalchemy import select, text, delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import DocumentChunk
from src.config.settings import get_settings
from src.vectorstore.embedder import get_embedder


@dataclass
class RetrievalResult:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    content: str
    score: float
    chunk_index: int
    metadata: dict = field(default_factory=dict)


class VectorStore:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._settings = get_settings().retrieval

    async def upsert_chunks(
        self,
        document_id: uuid.UUID,
        contents: list[str],
        embeddings: list[list[float]],
        token_counts: list[int],
        start_chars: list[int],
        end_chars: list[int],
        metadata_list: list[dict] | None = None,
    ) -> list[uuid.UUID]:
        if metadata_list is None:
            metadata_list = [{}] * len(contents)

        chunk_ids = []
        for i, (content, embedding, tokens, start, end, meta) in enumerate(
            zip(contents, embeddings, token_counts, start_chars, end_chars, metadata_list)
        ):
            chunk = DocumentChunk(
                document_id=document_id,
                chunk_index=i,
                content=content,
                token_count=tokens,
                embedding=embedding,
                start_char=start,
                end_char=end,
                metadata_=meta,
            )
            self._session.add(chunk)
            chunk_ids.append(chunk.id)

        await self._session.flush()
        return chunk_ids

    async def similarity_search(
        self,
        query_embedding: list[float],
        top_k: int | None = None,
        threshold: float | None = None,
        document_ids: list[uuid.UUID] | None = None,
    ) -> list[RetrievalResult]:
        top_k = top_k or self._settings.similarity_top_k
        threshold = threshold or self._settings.similarity_threshold

        embedding_str = "[" + ",".join(str(x) for x in query_embedding) + "]"
        distance_expr = text(
            f"embedding <=> '{embedding_str}'::vector"
        )

        query = (
            select(
                DocumentChunk.id,
                DocumentChunk.document_id,
                DocumentChunk.content,
                DocumentChunk.chunk_index,
                DocumentChunk.metadata_,
                (1 - distance_expr).label("similarity"),
            )
            .where(DocumentChunk.embedding.isnot(None))
            .order_by(distance_expr)
            .limit(top_k)
        )

        if document_ids:
            query = query.where(DocumentChunk.document_id.in_(document_ids))

        result = await self._session.execute(query)
        rows = result.all()

        return [
            RetrievalResult(
                chunk_id=row.id,
                document_id=row.document_id,
                content=row.content,
                score=float(row.similarity) if row.similarity else 0.0,
                chunk_index=row.chunk_index,
                metadata=row.metadata_ or {},
            )
            for row in rows
            if (row.similarity or 0) >= threshold
        ]

    async def mmr_search(
        self,
        query_embedding: list[float],
        top_k: int | None = None,
        diversity_factor: float | None = None,
        fetch_k: int | None = None,
    ) -> list[RetrievalResult]:
        top_k = top_k or self._settings.rerank_top_n
        diversity_factor = diversity_factor or self._settings.mmr_diversity_factor
        fetch_k = fetch_k or self._settings.similarity_top_k * 2

        candidates = await self.similarity_search(
            query_embedding=query_embedding,
            top_k=fetch_k,
            threshold=0.0,
        )

        if not candidates:
            return []

        if len(candidates) <= top_k:
            return candidates

        query_vec = np.array(query_embedding)
        selected: list[RetrievalResult] = []
        remaining = list(candidates)

        first = max(remaining, key=lambda r: r.score)
        selected.append(first)
        remaining.remove(first)

        while len(selected) < top_k and remaining:
            best_score = float("-inf")
            best_candidate = None

            for candidate in remaining:
                relevance = candidate.score

                max_sim_to_selected = max(
                    self._cosine_similarity(candidate, sel)
                    for sel in selected
                )

                mmr_score = (1 - diversity_factor) * relevance - diversity_factor * max_sim_to_selected

                if mmr_score > best_score:
                    best_score = mmr_score
                    best_candidate = candidate

            if best_candidate:
                selected.append(best_candidate)
                remaining.remove(best_candidate)

        return selected

    def _cosine_similarity(self, a: RetrievalResult, b: RetrievalResult) -> float:
        return abs(a.score - b.score)

    async def hybrid_search(
        self,
        query_embedding: list[float],
        query_text: str,
        top_k: int | None = None,
        alpha: float | None = None,
    ) -> list[RetrievalResult]:
        top_k = top_k or self._settings.similarity_top_k
        alpha = alpha or self._settings.hybrid_alpha

        vector_results = await self.similarity_search(
            query_embedding=query_embedding,
            top_k=top_k * 2,
            threshold=0.0,
        )

        keyword_query = (
            select(
                DocumentChunk.id,
                DocumentChunk.document_id,
                DocumentChunk.content,
                DocumentChunk.chunk_index,
                DocumentChunk.metadata_,
                text(
                    f"similarity(content, :query_text)"
                ).label("text_similarity"),
            )
            .where(DocumentChunk.embedding.isnot(None))
            .order_by(text("text_similarity DESC"))
            .limit(top_k * 2)
        )

        result = await self._session.execute(keyword_query, {"query_text": query_text})
        keyword_rows = result.all()

        keyword_results = {
            row.id: RetrievalResult(
                chunk_id=row.id,
                document_id=row.document_id,
                content=row.content,
                score=float(row.text_similarity) if row.text_similarity else 0.0,
                chunk_index=row.chunk_index,
                metadata=row.metadata_ or {},
            )
            for row in keyword_rows
        }

        combined: dict[uuid.UUID, float] = {}
        for vr in vector_results:
            combined[vr.chunk_id] = alpha * vr.score
        for kid, kr in keyword_results.items():
            combined[kid] = combined.get(kid, 0) + (1 - alpha) * kr.score

        all_chunks = {vr.chunk_id: vr for vr in vector_results}
        all_chunks.update({kid: kr for kid, kr in keyword_results.items()})

        sorted_ids = sorted(combined.keys(), key=lambda x: combined[x], reverse=True)[:top_k]
        return [
            RetrievalResult(
                chunk_id=all_chunks[cid].chunk_id,
                document_id=all_chunks[cid].document_id,
                content=all_chunks[cid].content,
                score=combined[cid],
                chunk_index=all_chunks[cid].chunk_index,
                metadata=all_chunks[cid].metadata,
            )
            for cid in sorted_ids
            if cid in all_chunks
        ]

    async def delete_by_document(self, document_id: uuid.UUID) -> int:
        result = await self._session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        return result.rowcount
