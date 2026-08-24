from typing import List

from pydantic import BaseModel, Field


class KeywordOutput(BaseModel):
    keywords: List[str] = Field(
        default_factory=list,
        description="2-5 short Indonesian legal search terms extracted from the query",
    )
