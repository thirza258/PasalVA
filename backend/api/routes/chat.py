from api.models.models import QueryRequest
from core.app_pipeline import AppPipeline
from services.pipeline_service import HybridRAGPipeline
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import StreamingResponse
import logging, json, random
from datetime import datetime
import typing
from starlette.websockets import WebSocketState
from services.speech_service import SpeechService
import asyncio 
from core.config import get_settings
from core.database import Database

settings = get_settings()

# Define instances
router = APIRouter()
speech_service = SpeechService()
rag_pipeline = AppPipeline()  # Use AppPipeline which includes RAG and PasalService

@router.websocket("/ws/chat")
async def ask_question(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            # Use receive() to catch both text and binary messages
            message = await websocket.receive()

            if "text" in message:
                request = json.loads(message["text"])
                msg_type = request.get("type", "text_query") 

                if msg_type == "text_query":
                    query = request.get("query")
                    keyword = request.get("keyword", None)

                    if not query:
                        await websocket.send_text(json.dumps({"error": "Query is required"}))
                        continue

                    response = rag_pipeline.query(query, keyword=keyword, top_k=settings.TOP_K)
                    response["type"] = "rag_response"
                    await websocket.send_text(json.dumps(response))

                # B. Start Audio Stream Command
                elif msg_type == "audio_start":
                    keyword = request.get("keyword", None)
                    
                    # Define an async generator to capture incoming audio frames
                    async def audio_stream_generator() -> typing.AsyncIterator[bytes]:
                        while True:
                            audio_msg = await websocket.receive()
                            if "bytes" in audio_msg:
                                yield audio_msg["bytes"]  # Yield binary chunk
                            elif "text" in audio_msg:
                                ctrl_data = json.loads(audio_msg["text"])
                                if ctrl_data.get("type") == "audio_end":
                                    break # Stop generator when frontend says audio is done

                    try:
                        transcribed_text = await speech_service.transcribe_speech(audio_stream_generator())
                        
                        if not transcribed_text:
                            await websocket.send_text(json.dumps({"error": "Could not hear any speech."}))
                            continue
                        
                        await websocket.send_text(json.dumps({
                            "type": "transcription",
                            "text": transcribed_text
                        }))

                        response = rag_pipeline.query(transcribed_text, keyword=keyword, top_k=settings.TOP_K)
                        response["type"] = "rag_response"
                        await websocket.send_text(json.dumps(response))

                    except Exception as e:
                        print(f"Error processing audio: {e}")
                        await websocket.send_text(json.dumps({"error": "Failed to transcribe audio."}))

            elif "bytes" in message:
                pass

    except WebSocketDisconnect:
        print("WebSocket disconnected")
    except Exception as e:
        print(f"Error in WebSocket: {e}")
        if websocket.application_state == WebSocketState.CONNECTED:
            await websocket.send_text(json.dumps({"error": "An error occurred while processing your request."}))
            
@router.post("/query")
def query_endpoint(request: QueryRequest):
    query = request.query
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")
    
    response = rag_pipeline.process_query(query)
    return response