from api.models.models import QueryRequest
from core.app_pipeline import AppPipeline
from services.pipeline_service import HybridRAGPipeline
from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import StreamingResponse
import logging, json, random
from datetime import datetime
import tempfile
from starlette.websockets import WebSocketState
from services.speech_service import SpeechService
from common.utils import stt_async
import asyncio 
from core.config import get_settings
import os
from core.database import Database
import uuid
import base64

settings = get_settings()

# Define instances
router = APIRouter()
rag_pipeline = AppPipeline()  # Use AppPipeline which includes RAG and PasalService

@router.post("/voice")
async def process_voice(audio: UploadFile = File(...)):
    temp_wav_path = None
    tts_output_path = None
    
    try:
        # 1. Save uploaded audio to a temporary WAV file
        content = await audio.read()
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
            tmp.write(content)
            temp_wav_path = tmp.name

        # 2. STT using your existing async chunk-based pipeline
        # This internally uses soundfile + Whisper via stt_async
        transcription = await stt_async(temp_wav_path)

        # 3. Pass transcription directly to RAG pipeline
        response_text = rag_pipeline.process_query(transcription)

        # 4. TTS Generation (replace with your actual HF model call)
        tts_output_path = f"temp_tts_{uuid.uuid4().hex}.wav"
        
        # Example placeholder: replace with your actual TTS synthesis function
        # tts_model.synthesize(response_text, output_path=tts_output_path)
        
        # Encode TTS audio to base64 for frontend playback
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

@router.post("/query")
def query_endpoint(request: QueryRequest):
    query = request.query
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")
    
    response = rag_pipeline.process_query(query)
    return response