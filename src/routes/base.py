import asyncio
import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from helpers.config import Settings, get_settings

base_router = APIRouter(prefix="/api/v1", tags=["api_v1"])
logger = logging.getLogger(__name__)


async def check_dependency(operation, name: str) -> bool:
    try:
        await operation
        return True
    except Exception:
        logger.warning("%s readiness check failed", name)
        return False


@base_router.get("/")
async def read_root(request: Request, app_settings: Settings = Depends(get_settings)):
    mongo, vectors = await asyncio.gather(
        check_dependency(request.app.db_client.command("ping"), "MongoDB"),
        check_dependency(asyncio.to_thread(request.app.vectordb_client.list_all_collections), "Vector database"),
    )
    ready = mongo and vectors
    return JSONResponse(status_code=200 if ready else 503, content={
        "app name": app_settings.APP_NAME,
        "app version": app_settings.APP_VERSION,
        "application status": "healthy" if ready else "unhealthy",
        "transformer model in embedding backend": app_settings.EMBEDDING_BACKEND,
        "transformer model in generation backend": app_settings.GENERATION_BACKEND,
        "mongo_db_health_check": "MongoDB connection successful" if mongo else "MongoDB connection failed",
        "vector_db_health_check_dir": "Vector database connection successful" if vectors else "Vector database connection failed",
    })
