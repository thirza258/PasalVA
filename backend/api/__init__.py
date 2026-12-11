from fastapi import APIRouter

from api.routes import admin, chat, history, legal

api_router = APIRouter()
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])

# Versioned contracts. The unversioned /legal alias is retained for the
# existing frontend and external clients; /api/v1 is the stable surface.
api_router.include_router(legal.router, prefix="/api/v1/legal", tags=["legal-intelligence"])
api_router.include_router(history.router, prefix="/api/v1/history", tags=["research-history"])
api_router.include_router(admin.router, prefix="/api/v1/admin", tags=["administrator"])

# Backward-compatible aliases.
api_router.include_router(legal.router, prefix="/legal", tags=["legal-intelligence"])
api_router.include_router(history.router, prefix="/history", tags=["research-history"])
api_router.include_router(admin.router, prefix="/admin", tags=["administrator"])