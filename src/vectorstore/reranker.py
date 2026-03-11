from dataclasses import dataclass
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config.settings import get_settings
from src.vectorstore.store import RetrievalResult


RERANK_SYSTEM_PROMPT = """You are a relevance scoring engine. Given a query and a document passage, 
score the relevance of the passage to the query on a scale of 0.0 to 1.0.

Scoring criteria:
- 1.0: The passage directly and completely answers the query
- 0.7-0.9: The passage is highly relevant and contains most of the needed information
- 0.4-0.6: The passage is somewhat relevant but only partially addresses the query
- 0.1-0.3: The passage has minimal relevance to the query
- 0.0: The passage is completely irrelevant

Respond with ONLY a single float number between 0.0 and 1.0. No explanation."""


@dataclass
class RerankResult:
    results: list[RetrievalResult]
    original_count: int
    reranked_count: int


class CrossEncoderReranker:
    def __init__(self) -> None:
        settings = get_settings()
        self._client = AsyncOpenAI(api_key=settings.llm.openai_api_key)
        self._model = settings.llm.openai_model
        self._top_n = settings.retrieval.rerank_top_n

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def _score_passage(self, query: str, passage: str) -> float:
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": RERANK_SYSTEM_PROMPT},
                {"role": "user", "content": f"Query: {query}\n\nPassage: {passage[:2000]}"},
            ],
            temperature=0.0,
            max_tokens=10,
        )
        raw = response.choices[0].message.content.strip()
        try:
            score = float(raw)
            return max(0.0, min(1.0, score))
        except (ValueError, TypeError):
            return 0.5

    async def rerank(
        self,
        query: str,
        results: list[RetrievalResult],
        top_n: int | None = None,
    ) -> RerankResult:
        top_n = top_n or self._top_n

        if not results:
            return RerankResult(results=[], original_count=0, reranked_count=0)

        scored_results: list[tuple[float, RetrievalResult]] = []
        for result in results:
            rerank_score = await self._score_passage(query, result.content)
            combined_score = 0.6 * rerank_score + 0.4 * result.score
            scored_results.append((combined_score, result))

        scored_results.sort(key=lambda x: x[0], reverse=True)
        top_results = scored_results[:top_n]

        reranked = [
            RetrievalResult(
                chunk_id=r.chunk_id,
                document_id=r.document_id,
                content=r.content,
                score=score,
                chunk_index=r.chunk_index,
                metadata=r.metadata,
            )
            for score, r in top_results
        ]

        return RerankResult(
            results=reranked,
            original_count=len(results),
            reranked_count=len(reranked),
        )
