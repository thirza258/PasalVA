
from services.chunk_service import ChunkService
from services.llm_service import LLMService
from services.pasal_service import PasalService
from services.pipeline_service import HybridRAGPipeline
from services.speech_service import SpeechService
from services.evaluator_service import EvaluatorService
import chromadb

class AppPipeline:
    def __init__(self):
        self.speech_service = SpeechService()
        self.rag_pipeline = HybridRAGPipeline()
        self.chunk_service = ChunkService()
        self.llm_service = LLMService(max_history_size=5)
        self.evaluator_service = EvaluatorService()
        self.pasal_service = PasalService()
        
    def process_query(self, query):
        query = query.strip()
        if not query:
            return {
                "answer": "Please provide a valid query.",
                "source_documents": []
            }
            
        keywords = self.llm_service.extract_keywords(query)
            
        retrived_docs, retrived_metas = self.rag_pipeline.retrieve(query, keyword=keywords)
        decision = self.evaluator_service.evaluate(query, retrived_docs, retrived_metas)
        
        if decision == "correct":
            response = self.llm_service.generate_answer(query, "\n\n---\n\n".join(retrived_docs), retrived_metas)
        elif decision == "ambiguous" or decision == "incorrect":
            pasal_info = self.pasal_service.get_relevant_pasal_info(query)
            response = self.llm_service.generate_answer(query, pasal_info, [])
            
        return {
            "answer": response,
            "source_documents": retrived_docs if decision == "correct" else [pasal_info]
        }
            
    
    
    