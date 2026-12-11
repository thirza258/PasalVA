from __future__ import annotations

import base64
import logging
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response

from api.models.models import HealthResponse, QueryRequest, QueryResponse, TTSRequest
from common.utils import stt_async, tts_bytes_async
from core.deps import get_pipeline, get_speech_service

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_AUDIO_BYTES = 25 * 1024 * 1024  # ~25 minutes of 16 kHz mono PCM


@router.post("/query", response_model=QueryResponse)
def query_endpoint(request: QueryRequest, pipeline: Any = Depends(get_pipeline)):
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")

    try:
        return pipeline.process_query(query)
    except Exception as exc:
        logger.exception("query failed")
        raise HTTPException(status_code=500, detail=f"Query failed: {exc}") from exc


@router.post("/voice")
async def process_voice(
    audio: UploadFile = File(...),
    pipeline: Any = Depends(get_pipeline),
    speech: Any = Depends(get_speech_service),
):
    """Transcribe audio, answer it, and return the answer as speech."""
    if audio.content_type and not (
        audio.content_type.startswith("audio/")
        or audio.content_type == "application/octet-stream"
    ):
        raise HTTPException(
            status_code=415,
            detail="Unsupported audio content type",
        )
    content = await audio.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty audio upload")
    if len(content) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio file too large")

    try:
        # Bytes straight through — no temp file, and no path/bytes confusion.
        transcription = (await stt_async(content, service=speech)).strip()
    except Exception as exc:
        logger.exception("transcription failed")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {exc}") from exc

    if not transcription:
        return {
            "transcript": "",
            "response": "Maaf, saya tidak dapat menangkap suara Anda. Silakan coba lagi.",
            "source_documents": [],
            "sources": [],
            "tts_audio_base64": "",
        }

    try:
        result = pipeline.process_query(transcription)
    except Exception as exc:
        logger.exception("query failed")
        raise HTTPException(status_code=500, detail=f"Query failed: {exc}") from exc

    answer = (result.get("answer") or "").strip()

    # The original endpoint invented a random filename, never synthesized
    # anything into it, then base64'd it only `if os.path.exists(...)` — so the
    # field was unconditionally empty and the UI never spoke.
    tts_base64 = ""
    try:
        audio_bytes = await tts_bytes_async(answer, service=speech)
        if audio_bytes:
            tts_base64 = base64.b64encode(audio_bytes).decode("ascii")
    except Exception as exc:
        # A voice answer without audio still beats a 500.
        logger.error("TTS for voice response failed: %s", exc, exc_info=True)

    return {
        "transcript": transcription,
        "response": answer,
        "source_documents": result.get("source_documents", []),
        "sources": result.get("sources", []),
        "decision": result.get("decision"),
        "tts_audio_base64": tts_base64,
    }


@router.post("/tts")
async def generate_tts(request: TTSRequest, speech: Any = Depends(get_speech_service)):
    text = request.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text is required")

    try:
        audio = await tts_bytes_async(text, service=speech)
    except Exception as exc:
        logger.exception("TTS failed")
        raise HTTPException(status_code=500, detail=f"TTS generation failed: {exc}") from exc

    if not audio:
        raise HTTPException(status_code=422, detail="Text produced no speakable audio")

    # A plain Response with a correct Content-Length lets the browser seek,
    # which a StreamingResponse over an in-memory buffer does not.
    return Response(
        content=audio,
        media_type="audio/wav",
        headers={"Content-Disposition": 'inline; filename="response.wav"'},
    )


@router.get("/health", response_model=HealthResponse)
def health(pipeline: Any = Depends(get_pipeline)):
    return pipeline.health()
