from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class DatabaseSettings(BaseSettings):
    url: str = "postgresql+asyncpg://orchestrator:orchestrator_secret@localhost:5432/orchestrator_db"
    pool_size: int = 20
    max_overflow: int = 10
    pool_timeout: int = 30
    pool_recycle: int = 1800
    echo: bool = False

    model_config = SettingsConfigDict(env_prefix="DATABASE_", env_file=".env")


class LLMSettings(BaseSettings):
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    max_tokens: int = 4096
    temperature: float = 0.1
    request_timeout: int = 60
    max_retries: int = 3

    model_config = SettingsConfigDict(env_file=".env")


class ChunkingSettings(BaseSettings):
    chunk_size: int = 512
    chunk_overlap: int = 64
    min_chunk_size: int = 50
    semantic_threshold: float = 0.85

    model_config = SettingsConfigDict(env_prefix="CHUNK_", env_file=".env")


class RetrievalSettings(BaseSettings):
    similarity_top_k: int = 10
    rerank_top_n: int = 5
    similarity_threshold: float = 0.3
    mmr_diversity_factor: float = 0.3
    hybrid_alpha: float = 0.7

    model_config = SettingsConfigDict(env_file=".env")


class OrchestratorSettings(BaseSettings):
    hallucination_threshold: float = 0.7
    max_hallucination_retries: int = 2
    max_conversation_history: int = 20
    conversation_summary_threshold: int = 15

    model_config = SettingsConfigDict(env_file=".env")


class AppSettings(BaseSettings):
    app_name: str = "Context-Aware Agentic Orchestrator"
    app_version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"
    cors_origins: list[str] = ["*"]
    rate_limit_per_minute: int = 60
    redis_url: str = "redis://localhost:6379/0"

    database: DatabaseSettings = DatabaseSettings()
    llm: LLMSettings = LLMSettings()
    chunking: ChunkingSettings = ChunkingSettings()
    retrieval: RetrievalSettings = RetrievalSettings()
    orchestrator: OrchestratorSettings = OrchestratorSettings()

    model_config = SettingsConfigDict(env_file=".env")


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    return AppSettings()
