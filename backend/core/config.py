from functools import lru_cache
from pydantic_settings import BaseSettings
import os
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    DB_USER: str = os.getenv("DB_USER", "pasal_user")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "pasal_password")
    DB_HOST: str = os.getenv("DB_HOST", "localhost")
    DB_PORT: str = os.getenv("DB_PORT", "5432")
    DB_NAME: str = os.getenv("DB_NAME", "pasal_db")

    
    TTS_MODEL: str = "facebook/mms-tts-ind"
    STT_MODEL: str = "openai/whisper-small"
    DENSE_RAG_COLLECTION: str = os.getenv("DENSE_RAG_COLLECTION", "pasal_dense_rag")
    SPARSE_RAG_COLLECTION: str = os.getenv("SPARSE_RAG_COLLECTION", "pasal_sparse_rag")
    
    DENSE_EMBEDDING_MODEL: str = os.getenv("DENSE_EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-0.6B")
    TOP_K: int = int(os.getenv("TOP_K", "5"))

    LLM_MODEL: str = "gemma3:1b"
    LLM_BASE_URL: str = "http://127.0.0.1:11434"
    PASAL_BASE_URL: str = "https://pasal.id/api/v1"
    PASAL_API_KEY: str = os.getenv("PASAL_API_KEY", "Secret Key")

    VECTORSTORE_PATH: str = "vectorstore/"
    
    upper_threshold: float = 0
    lower_threshold: float = 0
    strip_threshold: float = 0
    
    class Config:
        env_file = ".env"

    @property
    def DATABASE_CONFIG(self):
        return {
            "user": self.DB_USER,
            "password": self.DB_PASSWORD,
            "host": self.DB_HOST,
            "port": self.DB_PORT,
            "database": self.DB_NAME
        }

@lru_cache()
def get_settings():
    return Settings() 