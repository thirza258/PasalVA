"""FastAPI application entry point.

Run with:  uvicorn server:app --reload   (from the `backend/` directory)
"""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api import api_router
from core.config import get_settings

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "PasalVA starting | llm=%s embed=%s reranker=%s chroma=%s:%s",
        settings.LLM_MODEL,
        settings.DENSE_EMBEDDING_MODEL,
        settings.RERANKER_MODEL,
        settings.CHROMA_HOST,
        settings.CHROMA_PORT,
    )
    yield

    # Only tear down the connection pool if something actually opened one.
    # Importing the module here instead would make shutdown depend on asyncpg
    # being installed, even for a deployment that never touches Postgres.
    database = sys.modules.get("core.database")
    if database is not None:
        await database.Database.close_pool()

    logger.info("PasalVA shut down")


app = FastAPI(
    # Was "HR Assistant API" — a leftover from a different project.
    title="PasalVA API",
    description="Indonesian legal voice assistant with retrieval-augmented generation.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    # allow_origins=["*"] with allow_credentials=True is rejected by browsers
    # and by Starlette, so the previous config silently broke credentialed
    # requests. Origins are configurable via CORS_ORIGINS.
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^https?://([a-zA-Z0-9-]+\.)*nevatal\.id(:[0-9]+)?$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health", tags=["meta"])
def health():
    """Liveness probe that does not construct the heavy pipeline."""
    return {"status": "ok", "service": "PasalVA"}
