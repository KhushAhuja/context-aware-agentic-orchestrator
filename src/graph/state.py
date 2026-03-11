from typing import TypedDict, Annotated
from langchain_core.messages import BaseMessage
from dataclasses import dataclass, field
import operator


@dataclass
class Citation:
    source_chunk_id: str
    document_id: str
    content_snippet: str
    relevance_score: float
    source_index: int


@dataclass
class RetrievalContext:
    chunk_id: str
    document_id: str
    content: str
    score: float
    chunk_index: int
    metadata: dict = field(default_factory=dict)


class OrchestratorState(TypedDict):
    query: str
    conversation_id: str
    intent: str
    intent_confidence: float
    intent_reasoning: str
    retrieval_results: list[RetrievalContext]
    reranked_results: list[RetrievalContext]
    generated_response: str
    hallucination_score: float
    hallucination_details: dict
    is_grounded: bool
    hallucination_retry_count: int
    citations: list[Citation]
    final_response: str
    messages: Annotated[list[BaseMessage], operator.add]
    node_execution_path: list[str]
    error: str | None
    metadata: dict
