import subprocess
from collections import deque
from typing import List
from backend.common.ai_interface import KeywordOutput
import torch
from langchain_ollama import ChatOllama
from backend.common.tooling import tool_search_pasal, tool_search_peraturan, tool_search_hukum_detail
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.agents import AgentExecutor, create_tool_calling_agent
import logging
from backend.core.config import get_settings
from backend.common.ai_interface import KeywordOutput
import json
import requests
from langchain.output_parsers import PydanticOutputParser

settings = get_settings()
logger = logging.getLogger(__name__)\

class LLMService:
    def __init__(self, max_history_size=3):
        self.template_version = "1.0.4"
        self.model_name = getattr(settings, "LLM_MODEL", "gemma4:31b-cloud")
        self.base_url = getattr(settings, "LLM_BASE_URL", "http://127.0.0.1:11434")

        self.chat_history = deque(maxlen=max_history_size)
        
        self.tools = [tool_search_pasal, tool_search_peraturan, tool_search_hukum_detail]
        
        self.model = self._initialize_model()
        self.agent_executor = self._initialize_agent()

    def _is_model_available(self) -> bool:
        try:
            result = subprocess.run(["ollama", "list"], capture_output=True, text=True, check=True)
            return self.model_name.lower() in result.stdout.lower()
        except Exception as e:
            logger.error(f"Failed to check Ollama models: {e}")
            return False

    def _download_model_if_needed(self):
        if self._is_model_available():
            logger.info(f"Model '{self.model_name}' already exists locally")
            return
        logger.warning(f"Model '{self.model_name}' not found locally. Downloading...")
        try:
            subprocess.run(["ollama", "pull", self.model_name], check=True)
            logger.info(f"Successfully downloaded model '{self.model_name}'")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to download model: {e}")
            raise RuntimeError(f"Unable to download Ollama model: {self.model_name}")

    def _initialize_model(self):
        """Initialize Ollama LLM model using ChatOllama (required for tools)."""
        self._download_model_if_needed()

        cuda_available = torch.cuda.is_available()
        logger.info(f"CUDA available: {cuda_available}")

        common_kwargs = {
            "model": self.model_name,
            "base_url": self.base_url,
            "temperature": 0.2,
            "num_ctx": 4096,
        }

        if cuda_available:
            logger.info("Using CUDA mode")
            torch.backends.cudnn.benchmark = True
            torch.backends.cuda.matmul.allow_tf32 = True
            
            return ChatOllama(**common_kwargs) 

        logger.warning("CUDA not available. Using CPU mode.")
        return ChatOllama(**common_kwargs)

    def _initialize_agent(self):
        """Creates the Agent that ties the LLM and the Tools together."""
        prompt = ChatPromptTemplate.from_messages([
            ("system", "You are a helpful Indonesian legal assistant. "
                       "You have access to tools that search legal databases. "
                       "If you don't know the answer, use the provided tools to search for the legal articles or regulations. "
                       "Always answer in Indonesian based on the results from your tools."),
            MessagesPlaceholder(variable_name="chat_history"),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"), 
        ])

        agent = create_tool_calling_agent(self.model, self.tools, prompt)
        
        return AgentExecutor(agent=agent, tools=self.tools, verbose=True)

    def generate_response(self, query: str) -> str:
        """Generate a response from the LLM Agent."""
        try:
            logger.info(f"Generating response for query: {query}")

            response = self.agent_executor.invoke({
                "input": query,
                "chat_history": list(self.chat_history)
            })

            final_answer = response["output"]

            self.chat_history.append(("human", query))
            self.chat_history.append(("ai", final_answer))

            return final_answer

        except Exception as e:
            logger.error(f"Failed to generate response: {e}")
            return "Sorry, I could not generate a response at this time."
        
    def get_keyword_from_query(self, query: str) -> List[str]:
        try:
            parser = PydanticOutputParser(pydantic_object=KeywordOutput)
            logger.info(f"Extracting keywords from query: {query}")

            prompt = f"""
                Extract the main keywords from the following legal query in Indonesian.

                Query:
                {query}

                {parser.get_format_instructions()}
                """

            response = self.model.generate(prompt)
            
            parsed = parser.parse(response.text)

            return parsed.keywords

        except Exception as e:
            logger.error(f"Failed to extract keywords: {e}")
            return []
        
    def generate_answer(self, query, context, metas) -> str:
        try:
            logger.info(f"Generating answer for query: {query} with context: {context}")

            prompt = f"""
                You are a helpful Indonesian legal assistant. 
                Based on the following context, answer the question in Indonesian.

                Context:
                {context}

                Question:
                {query}
            """

            response = self.model.generate(prompt)

            return {
                "response": response.text,
                "source_documents": metas
            }

        except Exception as e:
            logger.error(f"Failed to generate answer: {e}")
            return "Sorry, I could not generate an answer at this time."
    