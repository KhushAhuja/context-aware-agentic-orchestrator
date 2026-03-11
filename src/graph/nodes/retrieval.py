import time

from src.db.engine import get_db_session
from src.graph.state import OrchestratorState, RetrievalContext
from src.vectorstore.embedder import get_embedder
from src.vectorstore.store import VectorStore
from src.vectorstore.reranker import CrossEncoderReranker


async def retrieve_context(state: OrchestratorState) -> dict:
    start = time.monotonic()
    query = state["query"]

    embedder = get_embedder()
    query_embedding = await embedder.embed_query(query)

    async with get_db_session() as session:
        store = VectorStore(session)
        raw_results = await store.mmr_search(
            query_embedding=query_embedding,
            top_k=10,
        )

    retrieval_results = [
        RetrievalContext(
            chunk_id=str(r.chunk_id),
            document_id=str(r.document_id),
            content=r.content,
            score=r.score,
            chunk_index=r.chunk_index,
            metadata=r.metadata,
        )
        for r in raw_results
    ]

    reranker = CrossEncoderReranker()
    rerank_result = await reranker.rerank(
        query=query,
        results=raw_results,
    )

    reranked_results = [
        RetrievalContext(
            chunk_id=str(r.chunk_id),
            document_id=str(r.document_id),
            content=r.content,
            score=r.score,
            chunk_index=r.chunk_index,
            metadata=r.metadata,
        )
        for r in rerank_result.results
    ]

    latency = int((time.monotonic() - start) * 1000)

    return {
        "retrieval_results": retrieval_results,
        "reranked_results": reranked_results,
        "node_execution_path": state.get("node_execution_path", []) + ["retrieval"],
        "metadata": {
            **state.get("metadata", {}),
            "retrieval_ms": latency,
            "raw_results_count": len(retrieval_results),
            "reranked_results_count": len(reranked_results),
        },
    }
