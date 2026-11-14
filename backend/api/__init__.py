from fastapi import APIRouter

from api.routes import chat, legal

api_router = APIRouter()
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
api_router.include_router(legal.router, prefix="/legal", tags=["legal-intelligence"])
# Also expose under /api/v1 for standard API versioning
api_router.include_router(legal.router, prefix="/api/v1/legal", tags=["legal-intelligence"])
