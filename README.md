# Context-Aware Agentic Orchestrator

A production-grade Retrieval-Augmented Generation (RAG) system using LangGraph for multi-node orchestration, pgvector for semantic search, and hallucination-mitigated response generation.

## Architecture

```
User Query → Intent Classifier → [Retrieval | Conversational | Clarification]
                                        ↓
                                 Response Synthesizer
                                        ↓
                                 Hallucination Guard → [Grounded → END | Retry → Synthesizer]
```

### LangGraph State Machine

The system uses a directed state graph with conditional routing:

1. **Intent Classifier** — Classifies queries into `technical_search`, `conversational`, `clarification`, or `off_topic` using LLM + keyword fallback
2. **Retrieval Node** — Executes vector similarity search with MMR diversity + cross-encoder re-ranking
3. **Response Synthesizer** — Generates RAG-based responses with conversation context
4. **Hallucination Guard** — Verifies claims against source documents, regenerates if groundedness score < threshold

### Vector Search Pipeline

- **Embedding**: OpenAI `text-embedding-3-small` (1536 dimensions)
- **Storage**: PostgreSQL + pgvector with IVFFlat indexing
- **Search**: Cosine similarity → MMR (Maximal Marginal Relevance) → Cross-encoder re-ranking
- **Hybrid**: Combined vector + trigram keyword search with configurable alpha blending

### Document Ingestion

- Multi-format support: PDF, Markdown, HTML, plain text
- Chunking strategies: Recursive character splitting, semantic sentence-boundary splitting
- Deduplication via SHA-256 content hashing
- Batch embedding with automatic retry

## Quick Start

### Prerequisites

- Docker & Docker Compose
- OpenAI API key

### Setup

```bash
cp .env.example .env
# Edit .env with your OPENAI_API_KEY

docker compose up -d

# Run migrations
make migrate

# Ingest sample documents
make ingest path=./sample_docs/

# Start development server
make dev
```

### API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/chat` | Send a query, get RAG response with citations |
| WS | `/api/v1/chat/stream` | Streaming chat with node-by-node progress |
| POST | `/api/v1/documents/upload` | Upload and ingest a document |
| GET | `/api/v1/documents` | List ingested documents |
| DELETE | `/api/v1/documents/{id}` | Remove a document |
| GET | `/api/v1/conversations` | List conversations |
| GET | `/api/v1/conversations/{id}` | Get conversation with messages |
| DELETE | `/api/v1/conversations/{id}` | Delete a conversation |
| GET | `/health` | System health check |

### Example Chat Request

```bash
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{
    "query": "How does the Kubernetes scheduler decide where to place a Pod?",
    "conversation_id": null
  }'
```

### Example Response

```json
{
  "response": "The Kubernetes scheduler uses a two-phase process...",
  "conversation_id": "550e8400-e29b-41d4-a716-446655440000",
  "intent": "technical_search",
  "intent_confidence": 0.95,
  "hallucination_score": 0.92,
  "is_grounded": true,
  "citations": [
    {
      "source_index": 1,
      "content_snippet": "The scheduler watches for newly created Pods...",
      "relevance_score": 0.89,
      "document_id": "..."
    }
  ],
  "node_path": ["intent_classifier", "retrieval", "response_synthesizer", "hallucination_guard"],
  "latency_ms": 2340
}
```

## Project Structure

```
src/
├── api/                    # FastAPI application layer
│   ├── app.py             # Application factory + lifespan
│   ├── dependencies.py    # DI for DB sessions
│   ├── middleware.py       # Request tracing + rate limiting
│   ├── schemas.py         # Pydantic models
│   └── routes/
│       ├── chat.py        # Chat (REST + WebSocket)
│       ├── documents.py   # Document management
│       ├── conversations.py
│       └── health.py
├── config/
│   ├── settings.py        # Pydantic Settings (env-based)
│   └── constants.py       # Enums and constants
├── db/
│   ├── engine.py          # Async SQLAlchemy + connection pool
│   ├── models.py          # ORM models (Document, Chunk, Conversation, Message)
│   └── migrations/        # Alembic migrations
├── graph/                  # LangGraph state machine
│   ├── state.py           # OrchestratorState TypedDict
│   ├── builder.py         # Graph construction + compilation
│   ├── edges.py           # Conditional routing functions
│   ├── memory.py          # Conversation memory (sliding window + summarization)
│   └── nodes/
│       ├── intent_classifier.py
│       ├── retrieval.py
│       ├── hallucination_guard.py
│       ├── response_synthesizer.py
│       └── conversational.py
├── ingestion/
│   ├── loader.py          # Multi-format document loaders
│   ├── chunker.py         # Recursive + semantic chunking
│   └── pipeline.py        # End-to-end ingestion orchestrator
├── llm/
│   ├── provider.py        # LLM client (retry, streaming, token tracking)
│   └── prompts.py         # All prompt templates
├── vectorstore/
│   ├── embedder.py        # Embedding client (batch + retry)
│   ├── store.py           # Vector store (cosine, MMR, hybrid search)
│   └── reranker.py        # Cross-encoder re-ranking
├── main.py                # Uvicorn entry point
└── cli.py                 # CLI for document ingestion
```

## Tech Stack

- **Framework**: FastAPI + Uvicorn
- **Orchestration**: LangGraph (state machine)
- **Database**: PostgreSQL 16 + pgvector
- **LLM**: OpenAI GPT-4o
- **Embeddings**: OpenAI text-embedding-3-small
- **ORM**: SQLAlchemy 2.0 (async)
- **Migrations**: Alembic
- **Caching**: Redis
- **Containerization**: Docker + Docker Compose
