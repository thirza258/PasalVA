from pydantic import BaseModel

class SessionChat(BaseModel):
    session_id: str
    query: str
    
class SessionHistory(BaseModel):
    history: list
    
class ChatResponse(BaseModel):
    session_id: str
    query: str
    response: str
    source_documents: list
    
class QueryRequest(BaseModel):
    query: str
    
class TTSRequest(BaseModel):
    text: str
    
