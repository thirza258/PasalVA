from functools import lru_cache
from pydantic.v1 import BaseSettings
import os
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    DB_USER: str = os.getenv("DB_USER", "postgres")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "password")
    DB_HOST: str = os.getenv("DB_HOST", "localhost")
    DB_PORT: str = os.getenv("DB_PORT", "5432")
    DB_NAME: str = os.getenv("DB_NAME", "pasalassistant")

    HF_EMBEDDING_MODEL: str = "Qwen/Qwen3-Embedding-0.6B"
    
    TTS_MODEL: str = "facebook/mms-tts-ind"
    STT_MODEL: str = "openai/whisper-small"
    

    LLM_MODEL: str = "gemma4:31b-cloud"
    LLM_BASE_URL: str = "http://127.0.0.1:11434"
    PASAL_BASE_URL: str = "https://pasal.id/api/v1"
    PASAL_API_KEY: str = os.getenv("PASAL_API_KEY", "Secret Key")

    VECTORSTORE_PATH: str = "vectorstore/"
    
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