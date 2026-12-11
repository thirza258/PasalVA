"""FastAPI application entry point.

Run with:  uvicorn server:app --reload   (from the `backend/` directory)
"""

from __future__ import annotations

import logging
import sys
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from api import api_router
from core.config import get_settings
from core.observability import (
    RequestObservation,
    execution_id_ctx,
    new_id,
    observability,
    request_id_ctx,
)
from core.reliability import PasalVAError
from core.security import RateLimiter, admin_audit_log

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)

rate_limiter = RateLimiter(
    limit_per_minute=settings.RATE_LIMIT_PER_MINUTE,
    admin_limit=settings.RATE_LIMIT_ADMIN_PER_MINUTE,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "PasalVA starting | env=%s llm=%s embed=%s reranker=%s chroma=%s:%s",
        settings.APP_ENV,
        settings.LLM_MODEL,
        settings.DENSE_EMBEDDING_MODEL,
        settings.RERANKER_MODEL,
        settings.CHROMA_HOST,
        settings.CHROMA_PORT,
    )
    if settings.REQUIRE_ADMIN_AUTH and not settings.ADMIN_API_KEY:
        logger.warning(
            "ADMIN_API_KEY is not configured; administrative write endpoints "
            "will respond 503 until a credential is set."
        )
    yield

    database = sys.modules.get("core.database")
    if database is not None:
        await database.Database.close_pool()

    logger.info("PasalVA shut down")


app = FastAPI(
    title="PasalVA API",
    description=(
        "Indonesian legal intelligence platform: evidence-backed research, "
        "hierarchical statutory retrieval, knowledge graph, compliance and "
        "reproducible evaluation."
    ),
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^https?://([a-zA-Z0-9-]+\.)*nevatal\.id(:[0-9]+)?$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-RateLimit-Remaining"],
)

if settings.TRUSTED_HOSTS_ENABLED:
    trusted_hosts = list(settings.allowed_hosts_list)
    # Starlette's TestClient uses `testserver`; allow it outside production so
    # the security middleware can stay enabled in the test suite.
    if settings.APP_ENV != "production" and "testserver" not in trusted_hosts:
        trusted_hosts.append("testserver")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts)


def _error_payload(
    request: Request,
    *,
    category: str,
    message: str,
    status_code: int,
    details: object = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or new_id("req")
    return JSONResponse(
        status_code=status_code,
        content={
            # `detail` keeps compatibility with the original frontend
            # readError() implementation.
            "detail": message,
            "error": {
                "category": category,
                "message": message,
                "details": details,
                "request_id": request_id,
                "execution_id": execution_id_ctx.get(),
            },
            "request_id": request_id,
        },
        headers={"X-Request-ID": request_id},
    )


@app.exception_handler(PasalVAError)
async def pasalva_error_handler(request: Request, exc: PasalVAError):
    return _error_payload(
        request,
        category=exc.category.value,
        message=exc.safe_message,
        status_code=exc.status_code,
        details={"stage": exc.stage, **(exc.details or {})},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return _error_payload(
        request,
        category="input_validation",
        message="Permintaan tidak valid.",
        status_code=422,
        details=exc.errors(),
    )


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    category = {
        401: "authentication",
        403: "authorization",
        404: "not_found",
        413: "request_too_large",
        422: "input_validation",
        429: "rate_limited",
        503: "service_unavailable",
    }.get(exc.status_code, "http_error")
    response = _error_payload(
        request,
        category=category,
        message=str(exc.detail),
        status_code=exc.status_code,
        details=None,
    )
    if exc.headers:
        for key, value in exc.headers.items():
            response.headers[key] = value
    return response


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return _error_payload(
        request,
        category="internal",
        message="Terjadi kesalahan internal.",
        status_code=500,
        details=None,
    )


@app.middleware("http")
async def observability_and_limits(request: Request, call_next):
    request_id = (
        request.headers.get(settings.REQUEST_ID_HEADER) or new_id("req")
    )[:128]
    token = request_id_ctx.set(request_id)
    request.state.request_id = request_id
    started = time.perf_counter()
    status_code = 500
    error_category = None
    path = request.url.path

    try:
        content_length = request.headers.get("content-length")
        # Voice uploads and ingestion documents have their own, stricter route
        # limits. This ceiling applies to JSON request bodies.
        if (
            content_length
            and not path.endswith("/chat/voice")
            and not path.endswith("/ingestion/documents")
            and not path.endswith("/ingestion/documents/from-url")
        ):
            try:
                length = int(content_length)
            except ValueError:
                length = 0
            if length > settings.MAX_REQUEST_BYTES:
                status_code = 413
                response = _error_payload(
                    request,
                    category="request_too_large",
                    message="Request body exceeds the configured limit.",
                    status_code=413,
                )
                response.headers["X-Request-ID"] = request_id
                return response

        if path not in {"/health", "/ready", "/openapi.json"} and not path.startswith(
            ("/docs", "/redoc")
        ):
            is_admin = path.startswith(("/admin", "/api/v1/admin"))
            allowed, remaining, retry_after = rate_limiter.check(
                request.client.host if request.client else "unknown", admin=is_admin
            )
            if not allowed:
                status_code = 429
                response = _error_payload(
                    request,
                    category="rate_limited",
                    message="Too many requests. Please retry later.",
                    status_code=429,
                )
                response.headers["Retry-After"] = str(retry_after)
                response.headers["X-Request-ID"] = request_id
                return response
            request.state.rate_limit_remaining = remaining

        response = await call_next(request)
        status_code = response.status_code
        if status_code >= 400:
            error_category = "http_error"
        response.headers["X-Request-ID"] = request_id
        if hasattr(request.state, "rate_limit_remaining"):
            response.headers["X-RateLimit-Remaining"] = str(
                request.state.rate_limit_remaining
            )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "microphone=(self)"
        if path.startswith(("/admin", "/api/v1/admin")):
            admin_audit_log.record(
                request, status_code=status_code, request_id=request_id
            )
        return response
    except PasalVAError as exc:
        status_code = exc.status_code
        error_category = exc.category.value
        return _error_payload(
            request,
            category=exc.category.value,
            message=exc.safe_message,
            status_code=exc.status_code,
            details={"stage": exc.stage},
        )
    finally:
        duration_ms = int((time.perf_counter() - started) * 1000)
        observability.record_request(
            RequestObservation(
                request_id=request_id,
                method=request.method,
                path=path,
                status_code=status_code,
                duration_ms=duration_ms,
                timestamp=time.time(),
                error_category=error_category,
            )
        )
        request_id_ctx.reset(token)


app.include_router(api_router)


@app.get("/health", tags=["meta"])
def health():
    """Liveness probe that does not construct the heavy pipeline."""
    return {
        "status": "ok",
        "service": "PasalVA",
        "version": app.version,
        "environment": settings.APP_ENV,
    }


@app.get("/ready", tags=["meta"])
def readiness():
    """Dependency readiness, distinct from process liveness."""
    from services.platform_service import get_platform_service

    dependencies = get_platform_service().dependencies()
    status_code = 200 if dependencies["status"] == "ready" else 503
    return JSONResponse(
        content=dependencies,
        status_code=status_code,
    )