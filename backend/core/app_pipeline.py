
from typing import Any, Dict

from services.chunk_service import ChunkService
from services.llm_service import LLMService
from services.pasal_service import PasalService
# from services.pipeline_service import HybridRAGPipeline
from services.rag_service import DenseRAGService, SparseRAGService
from services.speech_service import SpeechService
from services.evaluator_service import EvaluatorService
import logging

logger = logging.getLogger(__name__)

class AppPipeline:
    def __init__(self):
        
        self.speech_service = SpeechService()
        self.rag_pipeline = DenseRAGService()
        self.chunk_service = ChunkService()
        self.llm_service = LLMService(max_history_size=5)
        self.evaluator_service = EvaluatorService()
        self.pasal_service = PasalService()
        
    def process_query(self, query):
        query = query.strip()
        logger.info(f"Processing query: {query}")
        if not query:
            return {
                "answer": "Please provide a valid query.",
                "source_documents": []
            }

        # --- Step 1: Ensure collection is populated before retrieval ---
        self._ensure_populated(query)

        logger.info("Extracting keywords...")
        keywords = self.llm_service.get_keyword_from_query(query)
        logger.info(f"Extracted keywords: {keywords}")
        
        for kw in keywords:
            self._ensure_populated(kw)

        # --- Step 2: Retrieve from RAG ---
        try:
            retrieved_docs, retrieved_metas = self.rag_pipeline.retrieve(query, keyword=keywords)
        except Exception as e:
            logger.error(f"Retrieval failed: {e}, attempting populate + retry...")
            self._populate_from_pasal(query, keywords)
            try:
                retrieved_docs, retrieved_metas = self.rag_pipeline.retrieve(query, keyword=keywords)
            except Exception as e2:
                logger.error(f"Retrieval failed again after populate: {e2}")
                retrieved_docs, retrieved_metas = [], []

        # --- Step 3: Evaluate retrieved docs ---
        try:
            decision = self.evaluator_service.evaluate(query, retrieved_docs, retrieved_metas)
        except Exception as e:
            logger.error(f"Evaluator failed: {e}")
            decision = "incorrect"
        logger.info(f"Evaluator decision: {decision}")

        # --- Step 4: Generate answer based on decision ---
        pasal_info = None

        if decision == "correct" and retrieved_docs:
            try:
                response = self.llm_service.generate_answer_with_context(
                    query,
                    "\n\n---\n\n".join(retrieved_docs),
                    retrieved_metas
                )
            except Exception as e:
                logger.error(f"LLM answer generation failed: {e}")
                decision = "incorrect"  # fall through to pasal fallback

        if decision in ("ambiguous", "incorrect") or not retrieved_docs:
            logger.info("Decision is bad or no docs — fetching from Pasal and repopulating...")
            pasal_info = self._populate_from_pasal(query, keywords)

            if pasal_info:
                try:
                    response = self.llm_service.generate_answer_with_context(query, pasal_info, [])
                except Exception as e:
                    logger.error(f"LLM answer generation from Pasal info failed: {e}")
                    response = "Sorry, I couldn't generate an answer at this time."
            else:
                response = "Sorry, I couldn't find relevant information for your query."

        return {
            "answer": response,
            "source_documents": retrieved_docs if decision == "correct" else ([pasal_info] if pasal_info else [])
        }


    def _ensure_populated(self, query: str):
        """Check collection size and populate if empty."""
        try:
            count = self.rag_pipeline.chroma_client.get_collection_count()
            logger.info(f"Current collection count: {count}")
            

            if count == 0:
                logger.info("Collection is empty, populating from Pasal...")
                self._populate_from_pasal(query)
        except Exception as e:
            logger.error(f"Failed to check/populate collection: {e}")


    def _populate_from_pasal(self, query: str, keywords: list = None) -> str | None:
        """
        Fetch from Pasal, populate the RAG collection, and return
        a flat string of pasal_info for immediate LLM use.
        Returns None if everything fails.
        """
        search_terms = [query]

        # Also search by each keyword individually for broader coverage
        if keywords:
            search_terms += keywords

        pasal_info_parts = []
        populated = False

        for term in search_terms:
            try:
                logger.info(f"Fetching Pasal data for term: '{term}'")
                pasal_response = self.pasal_service.search_pasal(term)

                snippets, metadatas = self.pasal_service._get_snippets_and_metadata(pasal_response)

                if snippets:
                    self.rag_pipeline.populate(documents=snippets, metadatas=metadatas)
                    pasal_info_parts.extend(snippets)
                    populated = True
                    logger.info(f"Populated {len(snippets)} snippets for term: '{term}'")

            except Exception as e:
                logger.error(f"Pasal populate failed for term '{term}': {e}")
                continue  # try next term

        if not populated:
            logger.warning("All Pasal populate attempts failed.")
            return None

        return "\n\n---\n\n".join(pasal_info_parts)

