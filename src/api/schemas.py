from datetime import datetime
from pydantic import BaseModel, Field
import uuid


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4096)
    conversation_id: str | None = Field(default=None)
    chunking_method: str = Field(default="recursive")


class CitationResponse(BaseModel):
    source_index: int
    content_snippet: str
    relevance_score: float
    document_id: str


class ChatResponse(BaseModel):
    response: str
    conversation_id: str
    intent: str
    intent_confidence: float
    hallucination_score: float | None = None
    is_grounded: bool = True
    citations: list[CitationResponse] = []
    node_path: list[str] = []
    latency_ms: int = 0
    metadata: dict = {}


class DocumentUploadResponse(BaseModel):
    document_id: str
    filename: str
    chunk_count: int
    total_tokens: int
    embedding_tokens_used: int
    processing_time_ms: int
    status: str
    error: str | None = None


class DocumentListItem(BaseModel):
    id: str
    filename: str
    file_type: str
    file_size_bytes: int
    chunk_count: int
    status: str
    created_at: datetime


class DocumentListResponse(BaseModel):
    documents: list[DocumentListItem]
    total: int


class ConversationListItem(BaseModel):
    id: str
    title: str | None
    message_count: int
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    conversations: list[ConversationListItem]
    total: int


class MessageResponse(BaseModel):
    id: str
    role: str
    content: str
    sequence_number: int
    intent: str | None = None
    hallucination_score: float | None = None
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    id: str
    title: str | None
    message_count: int
    messages: list[MessageResponse]
    created_at: datetime


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    vector_extension: str
    uptime_seconds: float


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
    request_id: str | None = None
