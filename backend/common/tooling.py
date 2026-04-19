from backend.services.pasal_service import PasalService
from langchain.tools import tool
from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from typing import Optional
import json

pasal_service_instance = PasalService()

@tool
def tool_search_pasal(query: str, type: Optional[str] = None, limit: Optional[int] = 5) -> str:
    """
    Searches for specific legal articles (Pasal) based on a query.
    Use this when the user asks about specific articles, keywords inside a law, or general legal clauses.
    """
    try:
        result = pasal_service_instance.search_pasal(query=query, type=type, limit=limit)
        return json.dumps(result) # LLMs process JSON strings better from tools
    except Exception as e:
        return f"Error executing tool: {str(e)}"

@tool
def tool_search_peraturan(type: Optional[str] = None, year: Optional[int] = None, status: Optional[str] = None, limit: Optional[int] = 5) -> str:
    """
    Searches for general laws and regulations (Peraturan) based on type, year, or status.
    Use this when the user asks for a list of laws from a specific year, or wants to know if a law is active.
    """
    try:
        result = pasal_service_instance.search_peraturan(type=type, year=year, status=status, limit=limit)
        return json.dumps(result)
    except Exception as e:
        return f"Error executing tool: {str(e)}"

@tool
def tool_search_hukum_detail(frbr_uri: str) -> str:
    """
    Retrieves the specific detailed metadata and content of a specific law from its FRBR URI.
    Use this when you need more detailed information about a specific law, such as its full text, metadata, or related articles.
    """
    try:
        result = pasal_service_instance.search_hukum_detail(frbr_uri=frbr_uri)
        return json.dumps(result)
    except Exception as e:
        return f"Error executing tool: {str(e)}"