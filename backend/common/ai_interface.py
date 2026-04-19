from pydantic import BaseModel, Field
from typing import List

class KeywordOutput(BaseModel):
    keywords: List[str] = Field(description="List of extracted keywords")