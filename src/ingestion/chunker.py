from dataclasses import dataclass, field
from langchain_text_splitters import RecursiveCharacterTextSplitter
import tiktoken

from src.config.settings import get_settings
from src.config.constants import TOKEN_ENCODING


@dataclass
class Chunk:
    content: str
    chunk_index: int
    start_char: int
    end_char: int
    token_count: int
    metadata: dict = field(default_factory=dict)


class ChunkingEngine:
    def __init__(self) -> None:
        settings = get_settings()
        self._chunk_size = settings.chunking.chunk_size
        self._chunk_overlap = settings.chunking.chunk_overlap
        self._min_chunk_size = settings.chunking.min_chunk_size
        self._encoding = tiktoken.get_encoding(TOKEN_ENCODING)

    def _count_tokens(self, text: str) -> int:
        return len(self._encoding.encode(text))

    def recursive_split(self, text: str, metadata: dict | None = None) -> list[Chunk]:
        metadata = metadata or {}

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self._chunk_size * 4,
            chunk_overlap=self._chunk_overlap * 4,
            length_function=self._count_tokens,
            separators=["\n\n\n", "\n\n", "\n", ". ", " ", ""],
            keep_separator=True,
        )

        raw_chunks = splitter.split_text(text)
        chunks: list[Chunk] = []
        current_pos = 0

        for i, raw in enumerate(raw_chunks):
            cleaned = raw.strip()
            if not cleaned or self._count_tokens(cleaned) < self._min_chunk_size:
                continue

            start = text.find(cleaned[:50], current_pos)
            if start == -1:
                start = current_pos

            end = start + len(cleaned)
            current_pos = max(current_pos, start + 1)

            chunk = Chunk(
                content=cleaned,
                chunk_index=len(chunks),
                start_char=start,
                end_char=end,
                token_count=self._count_tokens(cleaned),
                metadata={**metadata, "chunking_method": "recursive"},
            )
            chunks.append(chunk)

        return chunks

    def semantic_split(self, text: str, metadata: dict | None = None) -> list[Chunk]:
        metadata = metadata or {}
        sentences = self._split_into_sentences(text)

        if len(sentences) <= 3:
            return self.recursive_split(text, metadata)

        groups: list[list[str]] = []
        current_group: list[str] = []
        current_tokens = 0

        for sentence in sentences:
            sentence_tokens = self._count_tokens(sentence)

            if current_tokens + sentence_tokens > self._chunk_size and current_group:
                groups.append(current_group)
                overlap_text = " ".join(current_group[-2:]) if len(current_group) >= 2 else ""
                current_group = [overlap_text] if overlap_text else []
                current_tokens = self._count_tokens(overlap_text) if overlap_text else 0

            current_group.append(sentence)
            current_tokens += sentence_tokens

        if current_group:
            groups.append(current_group)

        chunks: list[Chunk] = []
        current_pos = 0

        for group in groups:
            content = " ".join(group).strip()
            if not content or self._count_tokens(content) < self._min_chunk_size:
                continue

            start = text.find(content[:50], current_pos)
            if start == -1:
                start = current_pos
            end = start + len(content)
            current_pos = max(current_pos, start + 1)

            chunks.append(Chunk(
                content=content,
                chunk_index=len(chunks),
                start_char=start,
                end_char=end,
                token_count=self._count_tokens(content),
                metadata={**metadata, "chunking_method": "semantic"},
            ))

        return chunks

    def _split_into_sentences(self, text: str) -> list[str]:
        import re
        pattern = r'(?<=[.!?])\s+(?=[A-Z])'
        raw_sentences = re.split(pattern, text)
        return [s.strip() for s in raw_sentences if s.strip()]

    def chunk(self, text: str, method: str = "recursive", metadata: dict | None = None) -> list[Chunk]:
        if method == "semantic":
            return self.semantic_split(text, metadata)
        return self.recursive_split(text, metadata)
