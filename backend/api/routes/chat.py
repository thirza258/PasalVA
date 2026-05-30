from api.models.models import QueryRequest, TTSRequest
from core.app_pipeline import AppPipeline
from services.pipeline_service import HybridRAGPipeline
from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import StreamingResponse
import logging, json, random
from datetime import datetime
import tempfile
from starlette.websockets import WebSocketState
from services.speech_service import SpeechService
from common.utils import stt_async, tts_async
import asyncio 
from core.config import get_settings
import os
from core.database import Database
import uuid
import base64

settings = get_settings()

router = APIRouter()
rag_pipeline = AppPipeline() 

@router.post("/voice")
async def process_voice(audio: UploadFile = File(...)):
    temp_wav_path = None
    tts_output_path = None
    
    try:
        content = await audio.read()
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
            tmp.write(content)
            temp_wav_path = tmp.name

        transcription = await stt_async(temp_wav_path)

        response_text = rag_pipeline.process_query(transcription)

        tts_output_path = f"temp_tts_{uuid.uuid4().hex}.wav"
        
        tts_base64 = ""
        if os.path.exists(tts_output_path):
            with open(tts_output_path, "rb") as f:
                tts_base64 = base64.b64encode(f.read()).decode("utf-8")

        return {
            "transcript": transcription.strip(),
            "response": response_text["answer"].strip(),
            "source_documents": response_text.get("source_documents", []),
            "tts_audio_base64": tts_base64
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Voice processing failed: {str(e)}")
        
    finally:
        # Cleanup temp files
        for path in [temp_wav_path, tts_output_path]:
            if path and os.path.exists(path):
                try:
                    os.unlink(path)
                except OSError:
                    pass

@router.post("/tts")
async def generate_tts(request: TTSRequest):
    try:
        tts_output_path = await tts_async(request.text)
        with open(tts_output_path, "rb") as f:
            audio_content = f.read()
        return StreamingResponse(
            iter([audio_content]),
            media_type="audio/wav",
            headers={"Content-Disposition": f'attachment; filename="response.wav"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS generation failed: {str(e)}")

@router.post("/query")
def query_endpoint(request: QueryRequest):
    query = request.query
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")
    
    response = rag_pipeline.process_query(query)
    return response