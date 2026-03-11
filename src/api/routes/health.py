import time

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db
from src.api.schemas import HealthResponse
from src.config.settings import get_settings

router = APIRouter(tags=["health"])

_start_time = time.monotonic()


@router.get("/health", response_model=HealthResponse)
async def health_check(db: AsyncSession = Depends(get_db)):
    settings = get_settings()

    db_status = "unhealthy"
    vector_status = "unavailable"

    try:
        result = await db.execute(text("SELECT 1"))
        if result.scalar() == 1:
            db_status = "healthy"

        ext_result = await db.execute(
            text("SELECT installed_version FROM pg_available_extensions WHERE name = 'vector'")
        )
        row = ext_result.first()
        if row and row[0]:
            vector_status = f"v{row[0]}"
        else:
            vector_status = "not_installed"
    except Exception as e:
        db_status = f"error: {str(e)[:100]}"

    uptime = time.monotonic() - _start_time

    overall = "healthy" if db_status == "healthy" else "degraded"

    return HealthResponse(
        status=overall,
        version=settings.app_version,
        database=db_status,
        vector_extension=vector_status,
        uptime_seconds=round(uptime, 2),
    )
