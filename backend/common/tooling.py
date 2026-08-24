"""LangChain tool wrappers around the Pasal API.

The module used to build a ``PasalService`` at import time, which raised on a
missing API key and made the module unimportable. The service is now created on
first use.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Optional

from langchain_core.tools import tool

from services.pasal_service import PasalService


@lru_cache(maxsize=1)
def _pasal() -> PasalService:
    return PasalService()


@tool
def tool_search_pasal(query: str, type: Optional[str] = None, limit: Optional[int] = 5) -> str:
    """Search Indonesian legal articles (Pasal) by keyword.

    Use for questions about specific articles, clauses, or terms inside a law.
    """
    try:
        return json.dumps(_pasal().search_pasal(query=query, type=type, limit=limit))
    except Exception as exc:
        return f"Error executing tool: {exc}"


@tool
def tool_search_peraturan(
    type: Optional[str] = None,
    year: Optional[int] = None,
    status: Optional[str] = None,
    limit: Optional[int] = 5,
) -> str:
    """List Indonesian laws and regulations by type, year, or legal status.

    Use for "which laws from year X" or "is this regulation still in force".
    """
    try:
        return json.dumps(
            _pasal().search_peraturan(type=type, year=year, status=status, limit=limit)
        )
    except Exception as exc:
        return f"Error executing tool: {exc}"


@tool
def tool_search_hukum_detail(frbr_uri: str) -> str:
    """Fetch the full metadata and text of one law from its FRBR URI."""
    try:
        return json.dumps(_pasal().search_hukum_detail(frbr_uri=frbr_uri))
    except Exception as exc:
        return f"Error executing tool: {exc}"
