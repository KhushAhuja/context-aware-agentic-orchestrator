from enum import StrEnum


class IntentType(StrEnum):
    TECHNICAL_SEARCH = "technical_search"
    CONVERSATIONAL = "conversational"
    CLARIFICATION = "clarification"
    OFF_TOPIC = "off_topic"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class DocumentStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


SUPPORTED_FILE_EXTENSIONS = {".pdf", ".md", ".txt", ".html", ".htm"}

EMBEDDING_BATCH_SIZE = 100
MAX_DOCUMENT_SIZE_MB = 50
TOKEN_ENCODING = "cl100k_base"

INTENT_CLASSIFICATION_PROMPT_VERSION = "v2"
RETRIEVAL_PROMPT_VERSION = "v1"
HALLUCINATION_CHECK_VERSION = "v1"
