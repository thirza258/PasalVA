
from services.llm_service import LLMService
from services.rag_service import DenseRAGService, SparseRAGService
from core.config import get_settings
from typing import List, Dict, Any

settings = get_settings()

class HybridRAGPipeline:
    def __init__(self):    
        self.sparse_rag_service = SparseRAGService()
        self.dense_rag_service = DenseRAGService()
        
        self.llm_service = LLMService(max_history_size=5)
        
        self.top_k = settings.TOP_K
        
        
    def query(self, query: str, keyword: str = None, top_k: int = 5) -> dict:
        try:
            sparse_docs, sparse_metas = self.sparse_rag_service.retrieve(query, keyword=keyword)
            dense_docs, dense_metas = self.dense_rag_service.retrieve(query, keyword=keyword)

            fused_docs = self.reciprocal_rank_fusion(sparse_docs, dense_docs)
            final_docs = fused_docs[:top_k]
            
            final_metas = []
            for meta in sparse_metas + dense_metas:
                if meta['document'] in final_docs:
                    final_metas.append(meta)
            
            context = "\n\n---\n\n".join(final_docs)
            
            
            response = self.llm_service.generate_answer_with_context(query, context, final_metas)
            
            return response
        except Exception as e:
            print(f"Error in HybridRAGPipeline query: {e}")
            return {
                "answer": "Sorry, I couldn't process your request at this time.",
                "source_documents": []
            }
            
    def retrieve(self, query: str, keyword: List[str] = None) -> List[Dict[str, Any]]:
        try:
            sparse_docs, sparse_metas = self.sparse_rag_service.retrieve_with_keywords(query, keyword=keyword)
            dense_docs, dense_metas = self.dense_rag_service.retrieve(query)

            fused_docs = self.reciprocal_rank_fusion(sparse_docs, dense_docs)
            final_docs = fused_docs[:self.top_k]
            
            final_metas = []
            for meta in sparse_metas + dense_metas:
                if meta['document'] in final_docs:
                    final_metas.append(meta)
            
            return final_docs, final_metas
        except Exception as e:
            print(f"Error in HybridRAGPipeline retrieve: {e}")
            return []
    
    def reciprocal_rank_fusion(self, sparse_docs: List[str], dense_docs: List[str], k: int = 60) -> List[str]:
        """
        Combines two ranked lists of documents using the Reciprocal Rank Fusion (RRF) algorithm.
        Formula: RRF_Score = 1 / (k + rank)
        k is typically set to 60.
        """
        rrf_scores = {}
        
        def add_scores(docs: List[str]):
            for rank, doc in enumerate(docs, start=1):
                if doc not in rrf_scores:
                    rrf_scores[doc] = 0.0
                
                # Add the RRF score for this rank
                rrf_scores[doc] += 1.0 / (k + rank)
                
        add_scores(sparse_docs)
        add_scores(dense_docs)
        
        sorted_docs = sorted(rrf_scores.keys(), key=lambda doc: rrf_scores[doc], reverse=True)
        
        return sorted_docs[:self.top_k]
    
    def populate(self, documents: List[str], metadatas: List[Dict[str, Any]] = None):
        try:
            embeddings = self.dense_rag_service._get_embeddings(documents)
            self.sparse_rag_service.chroma_client.insert_to_chroma(
                collection_name=settings.SPARSE_RAG_COLLECTION,
                documents=documents,
                metadatas=metadatas,
                embeddings=embeddings,
                ids=[f"chunk_{i}" for i in range(len(documents))]
            )
            self.dense_rag_service.chroma_client.insert_to_chroma(
                collection_name=settings.DENSE_RAG_COLLECTION,
                documents=documents,
                metadatas=metadatas,
                embeddings=embeddings,
                ids=[f"chunk_{i}" for i in range(len(documents))]
            )
        except Exception as e:
            print(f"Error populating HybridRAGPipeline: {e}")


        
        