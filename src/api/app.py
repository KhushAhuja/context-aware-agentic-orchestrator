from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.config.settings import get_settings
from src.db.engine import initialize_engine, shutdown_engine
from src.api.middleware import RequestTracingMiddleware, RateLimitMiddleware
from src.api.routes.chat import router as chat_router
from src.api.routes.documents import router as documents_router
from src.api.routes.conversations import router as conversations_router
from src.api.routes.health import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await initialize_engine()

    from src.graph.builder import get_compiled_graph
    get_compiled_graph()

    yield

    await shutdown_engine()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "A context-aware RAG orchestrator using LangGraph for dynamic query routing, "
            "pgvector for semantic search, and hallucination-mitigated response generation."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_middleware(RequestTracingMiddleware)
    app.add_middleware(
        RateLimitMiddleware,
        max_requests=settings.rate_limit_per_minute,
    )

    app.include_router(chat_router)
    app.include_router(documents_router)
    app.include_router(conversations_router)
    app.include_router(health_router)

    return app
