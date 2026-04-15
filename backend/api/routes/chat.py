from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import StreamingResponse
import logging, json, random
from datetime import datetime
import typing
from starlette.websockets import WebSocketState
import asyncio 
from backend.core.config import get_settings
from backend.core.database import Database

settings = get_settings()

# Define instances
router = APIRouter()
llm_service = LLMService(settings)

