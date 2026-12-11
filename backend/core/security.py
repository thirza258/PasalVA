"""Administrative authentication and bounded in-process rate limiting."""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Deque, Dict, Optional, Tuple

from fastapi import Header, HTTPException, Request, status

from core.config import get_settings


def require_admin(
    x_admin_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, str]:
    """Validate an administrative credential.

    The API key is compared in constant time. If no key is configured the
    administrative *write* surface is closed rather than silently open; reads
    that do not need this dependency remain available.
    """
    settings = get_settings()
    if not settings.REQUIRE_ADMIN_AUTH:
        return {"actor": "admin-auth-disabled"}
    expected = settings.ADMIN_API_KEY.strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Administrative API is disabled until ADMIN_API_KEY is configured."
            ),
        )
    presented = (x_admin_key or "").strip()
    if not presented and authorization and authorization.lower().startswith("bearer "):
        presented = authorization[7:].strip()
    if not presented or not hmac.compare_digest(presented, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing administrative credential.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {"actor": "administrator"}


class RateLimiter:
    """Sliding-window limiter keyed by client + bucket.

    This is per-process and intentionally conservative. Multi-worker
    deployments should place a shared limiter at the reverse proxy as well.
    """

    def __init__(self, limit_per_minute: int = 120, admin_limit: int = 30):
        self.limit = limit_per_minute
        self.admin_limit = admin_limit
        self._events: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, *, admin: bool = False) -> Tuple[bool, int, int]:
        limit = self.admin_limit if admin else self.limit
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry = max(1, int(60 - (now - bucket[0])))
                return False, 0, retry
            bucket.append(now)
            return True, limit - len(bucket), 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


def client_key(request: Request) -> str:
    # Do not trust X-Forwarded-For unless a trusted proxy is configured; the
    # header is attacker-controlled in direct deployments.
    host = request.client.host if request.client else "unknown"
    return host



def audit_actor(request: Request) -> str:
    """Non-secret actor descriptor for audit logs."""
    return f"admin:{hashlib.sha256(client_key(request).encode()).hexdigest()[:12]}"


class AdminAuditLog:
    """Bounded audit trail for administrative requests.

    Records method, path, outcome and a hashed actor descriptor. Never records
    request bodies, credentials, legal documents or prompts.
    """

    def __init__(self, max_entries: int = 500):
        self._entries: Deque[Dict[str, object]] = deque(maxlen=max_entries)
        self._lock = threading.Lock()

    def record(
        self,
        request: Request,
        *,
        status_code: int,
        request_id: str,
    ) -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": audit_actor(request),
            "method": request.method,
            "path": request.url.path,
            "status_code": status_code,
            "request_id": request_id,
            "client": client_key(request),
        }
        with self._lock:
            self._entries.append(entry)

    def recent(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return list(self._entries)[-limit:][::-1]

    def reset(self) -> None:
        with self._lock:
            self._entries.clear()


admin_audit_log = AdminAuditLog()