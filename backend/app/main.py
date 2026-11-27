"""FastAPI application entry point and startup resource initialization."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import engine, init_db
from .routers.documents import router as documents_router
from .services.storage import MinioStorageService


storage_service = MinioStorageService(settings)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize database schema and object storage before serving requests."""

    try:
        app.state.storage_service = storage_service
        await init_db()
        await asyncio.to_thread(storage_service.ensure_bucket_exists)
        yield
    finally:
        await engine.dispose()


app = FastAPI(title="OSM API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
app.include_router(documents_router)
