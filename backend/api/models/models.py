from pydantic import BaseModel

class ChatRequest(BaseModel):
    employee_id: int
    language : str
    question: str | None = None

# Tambahkan model baru
class SpeechRequest(BaseModel):
    text: str
    language: str