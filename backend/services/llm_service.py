import subprocess
import logging
from collections import deque
from typing import List
import torch
from langchain_ollama import ChatOllama
from langchain_core.output_parsers import PydanticOutputParser
from core.config import get_settings
from common.ai_interface import KeywordOutput

from common.tooling import (
    tool_search_pasal,
    tool_search_peraturan,
    tool_search_hukum_detail,
)

settings = get_settings()

logger = logging.getLogger(__name__)


class LLMService:
    def __init__(self, max_history_size=3):
        self.template_version = "3.0.0"

        self.model_name = getattr(
            settings,
            "LLM_MODEL",
            "deepsee"
        )

        self.base_url = getattr(
            settings,
            "LLM_BASE_URL",
            "http://127.0.0.1:11434"
        )

        self.chat_history = deque(maxlen=max_history_size)

        self.model = self._initialize_model()

    def _is_model_available(self) -> bool:
        try:
            result = subprocess.run(
                ["ollama", "list"],
                capture_output=True,
                text=True,
                check=True
            )

            return (
                self.model_name.lower()
                in result.stdout.lower()
            )

        except Exception as e:
            logger.error(f"Failed checking model: {e}")
            return False

    def _download_model_if_needed(self):
        if self._is_model_available():
            logger.info(
                f"Model '{self.model_name}' already exists"
            )
            return

        logger.warning(
            f"Downloading model '{self.model_name}'"
        )

        subprocess.run(
            ["ollama", "pull", self.model_name],
            check=True
        )

    def _initialize_model(self):
        self._download_model_if_needed()

        cuda_available = torch.cuda.is_available()

        logger.info(f"CUDA available: {cuda_available}")

        if cuda_available:
            torch.backends.cudnn.benchmark = True
            torch.backends.cuda.matmul.allow_tf32 = True

        return ChatOllama(
            model=self.model_name,
            base_url=self.base_url,
            temperature=0.2,
            num_ctx=4096,
        )

    def get_keyword_from_query(
        self,
        query: str
    ) -> List[str]:

        try:
            structured_model = self.model.with_structured_output(KeywordOutput)

            prompt = f"""
    Extract the main legal keywords from this Indonesian query.

    Query:
    {query}
    """

            response = structured_model.invoke(prompt)

            return response.keywords

        except Exception as e:
            logger.error(f"Keyword extraction failed: {e}")

            return []

    def retrieve_context(
        self,
        query: str
    ):

        try:
            keywords = self.get_keyword_from_query(query)

            contexts = []

            for keyword in keywords:

                try:
                    pasal = tool_search_pasal.invoke(keyword)
                    contexts.append(str(pasal))
                except Exception as e:
                    logger.warning(
                        f"Pasal search failed: {e}"
                    )

                try:
                    peraturan = tool_search_peraturan.invoke(
                        keyword
                    )

                    contexts.append(str(peraturan))

                except Exception as e:
                    logger.warning(
                        f"Peraturan search failed: {e}"
                    )

                try:
                    detail = tool_search_hukum_detail.invoke(
                        keyword
                    )

                    contexts.append(str(detail))

                except Exception as e:
                    logger.warning(
                        f"Detail search failed: {e}"
                    )

            return "\n\n".join(contexts)

        except Exception as e:
            logger.error(f"Context retrieval failed: {e}")

            return ""

    def generate_answer(
        self,
        query: str
    ):

        try:
            context = self.retrieve_context(query)

            prompt = f"""
You are an Indonesian legal assistant.

Answer the user's question using the provided legal context.

If the context is insufficient,
say the information is unavailable.

Context:
{context}

Question:
{query}
"""

            response = self.model.invoke(prompt)

            answer = response.content

            self.chat_history.append({
                "query": query,
                "answer": answer
            })

            return {
                "response": answer,
                "context": context
            }

        except Exception as e:
            logger.error(f"Answer generation failed: {e}")

            return {
                "response": (
                    "Maaf, gagal menghasilkan jawaban."
                ),
                "context": ""
            }
            
    def generate_answer_with_context(
        self,
        query: str,
        context: str,
        metadatas: List[dict]
    ) -> str:
        try:
            prompt = f"""
You are an Indonesian legal assistant.
Answer the user's question using the provided legal context.
If the context is insufficient, say the information is unavailable.
Context:
{context}
Question:
{query}
"""

            response = self.model.invoke(prompt)

            answer = response.content

            self.chat_history.append({
                "query": query,
                "answer": answer
            })

            return answer
        except Exception as e:
            logger.error(f"Answer generation failed: {e}")
            return "Maaf, gagal menghasilkan jawaban."