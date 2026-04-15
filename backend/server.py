import os, sys
import logging

# Konfigurasi logging - tambahkan ini di awal file
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Matikan log yang tidak diinginkan
logging.getLogger('deepface').setLevel(logging.WARNING)
logging.getLogger('tensorflow').setLevel(logging.WARNING)

os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'

from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.api import api_router
from app.core.config import get_settings
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(ROOT_DIR)

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000") 

settings = get_settings()

app = FastAPI(title="HR Assistant API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logger = logging.getLogger(__name__)
logger.info(BASE_URL)

static_dir = Path(__file__).parent.parent / "static"
data_dir = Path(__file__).parent.parent / "data"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
app.mount("/data", StaticFiles(directory=str(data_dir)), name="data")

@app.get("/")
async def root():
    html_path = Path(__file__).parent / "templates" / "chat.html"
    with open(html_path, "r", encoding="utf-8") as f:
        html_content = f.read()
    modified_html = html_content.replace('__BASE_URL__', BASE_URL)
    return HTMLResponse(content=modified_html)

@app.get("/test-voice")
async def test_chat_page():
    html_path = Path(__file__).parent / "templates" / "test-voice.html"
    with open(html_path, "r", encoding="utf-8") as f:
        html_content = f.read()
    modified_html = html_content.replace('__BASE_URL__', BASE_URL)
    return HTMLResponse(content=modified_html)

@app.get("/test-chat")
async def test_chat_page():
    html_path = Path(__file__).parent / "templates" / "test-chat.html"
    with open(html_path, "r", encoding="utf-8") as f:
        html_content = f.read()
    modified_html = html_content.replace('__BASE_URL__', BASE_URL)
    return HTMLResponse(content=modified_html)

@app.get("/test-tts")
async def test_chat_page():
    html_path = Path(__file__).parent / "templates" / "test-tts.html"
    with open(html_path, "r", encoding="utf-8") as f:
        html_content = f.read()
    modified_html = html_content.replace('__BASE_URL__', BASE_URL)
    return HTMLResponse(content=modified_html)

app.include_router(api_router)