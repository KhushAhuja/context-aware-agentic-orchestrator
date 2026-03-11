from dataclasses import dataclass, field
import tiktoken
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config.settings import get_settings
from src.config.constants import EMBEDDING_BATCH_SIZE, TOKEN_ENCODING


@dataclass
class EmbeddingResult:
    embeddings: list[list[float]]
    token_count: int
    model: str


class EmbeddingClient:
    def __init__(self) -> None:
        settings = get_settings()
        self._client = AsyncOpenAI(api_key=settings.llm.openai_api_key)
        self._model = settings.llm.openai_embedding_model
        self._dimensions = settings.llm.embedding_dimensions
        self._encoding = tiktoken.get_encoding(TOKEN_ENCODING)
        self._total_tokens_used = 0

    def count_tokens(self, text: str) -> int:
        return len(self._encoding.encode(text))

    def count_tokens_batch(self, texts: list[str]) -> list[int]:
        return [self.count_tokens(t) for t in texts]

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        reraise=True,
    )
    async def _embed_batch(self, texts: list[str]) -> EmbeddingResult:
        response = await self._client.embeddings.create(
            input=texts,
            model=self._model,
            dimensions=self._dimensions,
        )
        embeddings = [item.embedding for item in response.data]
        token_count = response.usage.total_tokens
        self._total_tokens_used += token_count
        return EmbeddingResult(
            embeddings=embeddings,
            token_count=token_count,
            model=self._model,
        )

    async def embed_texts(self, texts: list[str]) -> EmbeddingResult:
        if not texts:
            return EmbeddingResult(embeddings=[], token_count=0, model=self._model)

        if len(texts) <= EMBEDDING_BATCH_SIZE:
            return await self._embed_batch(texts)

        all_embeddings: list[list[float]] = []
        total_tokens = 0

        for i in range(0, len(texts), EMBEDDING_BATCH_SIZE):
            batch = texts[i : i + EMBEDDING_BATCH_SIZE]
            result = await self._embed_batch(batch)
            all_embeddings.extend(result.embeddings)
            total_tokens += result.token_count

        return EmbeddingResult(
            embeddings=all_embeddings,
            token_count=total_tokens,
            model=self._model,
        )

    async def embed_query(self, query: str) -> list[float]:
        result = await self._embed_batch([query])
        return result.embeddings[0]

    @property
    def total_tokens_used(self) -> int:
        return self._total_tokens_used


_embedder: EmbeddingClient | None = None


def get_embedder() -> EmbeddingClient:
    global _embedder
    if _embedder is None:
        _embedder = EmbeddingClient()
    return _embedder
