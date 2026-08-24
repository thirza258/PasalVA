from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)


class SourceDocument(BaseModel):
    title: Optional[str] = None
    type: Optional[str] = None
    number: Optional[str | int] = None
    year: Optional[str | int] = None
    status: Optional[str] = None
    frbr_uri: Optional[str] = None
    citation: str = ""
    score: float = 0.0
    retriever: str = ""
    excerpt: str = ""


class QueryResponse(BaseModel):
    answer: str
    source_documents: List[str] = []
    sources: List[SourceDocument] = []
    decision: str = "incorrect"
    keywords: List[str] = []
    elapsed_ms: int = 0


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)


class VoiceResponse(BaseModel):
    transcript: str
    response: str
    source_documents: List[str] = []
    sources: List[SourceDocument] = []
    decision: Optional[str] = None
    tts_audio_base64: str = ""


class HealthResponse(BaseModel):
    vector_store: str
    documents: int = 0
    embedding_model: Optional[str] = None
    llm_model: Optional[str] = None
    reranker_model: Optional[str] = None
    pasal_api: Optional[str] = None
    error: Optional[str] = None


class SessionChat(BaseModel):
    session_id: str
    query: str


class SessionHistory(BaseModel):
    history: List[Dict[str, Any]] = []


class ChatResponse(BaseModel):
    session_id: str
    query: str
    response: str
    source_documents: List[str] = []
