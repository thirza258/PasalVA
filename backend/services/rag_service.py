from core.config import get_settings
import os
from typing import List, Dict, Any
from services.chroma_service import ChromaService
from openai import OpenAI
import chromadb
import ollama
from math import ceil
from nltk.tokenize import word_tokenize
import re
import numpy as np
from rank_bm25 import BM25Okapi
import logging

logger = logging.getLogger(__name__)

settings = get_settings()

class DenseRAGService:
    def __init__(self):
        self.base_url = settings.LLM_BASE_URL
        self.ollama_client = ollama.Client(host=self.base_url)
        self._populating = False
        
        self.embedding_model = settings.DENSE_EMBEDDING_MODEL
        self.llm_model = settings.LLM_MODEL
        self.top_k = settings.TOP_K
        self.documents: List[str] = []

        self.chroma_client = ChromaService(collection_name=settings.DENSE_RAG_COLLECTION)
        
    def _get_embeddings(self, texts: List[str], batch_size: int = 100) -> List[List[float]]:
        cleaned_texts = [text.replace("\n", " ") for text in texts]
        all_embeddings = []
        
        for i in range(0, len(cleaned_texts), batch_size):
            batch = cleaned_texts[i : i + batch_size]
            try:
                response = self.ollama_client.embed(
                    model=self.embedding_model,
                    input=batch
                )
                
                if not response.get('embeddings'):
                    print(f"Warning: No embedding data received from Ollama for batch {i // batch_size}")
                    continue
                    
                all_embeddings.extend(response['embeddings'])
                print(f"Embedded batch {i // batch_size + 1} / {ceil(len(cleaned_texts) / batch_size)}")

            except Exception as e:
                print(f"Error fetching embeddings for batch {i // batch_size}: {e}")
                continue

        if len(all_embeddings) != len(texts):
            print(f"Warning: expected {len(texts)} embeddings, got {len(all_embeddings)}")

        return all_embeddings
        
    def index_documents(self, documents: List[str], metadatas: List[Dict] = None) -> None:
        self.documents = list(documents)
        self.metadatas = metadatas if metadatas else [{"source": "ingestion"} for _ in self.documents]
        embeddings_list = self._get_embeddings(self.documents)
        
        if not embeddings_list:
            return
            
        ids = [f"doc_{i}" for i in range(len(self.documents))]
        
        self.chroma_client.insert_to_chroma(
            collection_name=settings.DENSE_RAG_COLLECTION,
            documents=self.documents,
            metadatas=self.metadatas,
            ids=ids
        )
            
    def retrieve(self, query: str, keyword: str = None, where_filter: Dict = None) -> tuple[List[str], List[Dict]]:
        if self.chroma_client.get_collection_count() == 0:
            print(f"Warning: Collection {self.chroma_client.collection.name} is empty.")
            return [], []  
            
        query_embeddings = self._get_embeddings([query])
        if not query_embeddings:
            return [], []
        
        count = self.chroma_client.get_collection_count()
        if where_filter:
            available = len(self.chroma_client.collection.get(where=where_filter)["documents"])
            count = available if available > 0 else count

        results = self.chroma_client.collection.query(
            query_embeddings=query_embeddings,
            n_results=min(self.top_k, count),
            where=where_filter,             
            include=["documents", "metadatas"]
        )
        
        if not results["documents"] or not results["documents"][0]:
            return [], []
            
        documents = results["documents"][0]

        metadatas = (
            results.get("metadatas", [[]])[0]
            if results.get("metadatas")
            else []
        )

        return documents, metadatas
    
    def populate(self, documents: List[str], metadatas: List[Dict[str, Any]] = None):
        if self._populating:
            logger.warning("populate() called recursively - skipping")
            return
        try:
            self._populating = True
            embeddings = self._get_embeddings(documents)
            self.chroma_client.insert_to_chroma(
                collection_name=settings.DENSE_RAG_COLLECTION,
                documents=documents,
                metadatas=metadatas,
                embeddings=embeddings,
                ids=[f"chunk_{i}" for i in range(len(documents))]
            )
        except Exception as e:
            print(f"Error populating HybridRAGPipeline: {e}")
        finally:
            self._populating = False
    
class SparseRAGService:
    def __init__(self):
        self.bm25 = None
        self.documents: List[str] = []
        self.metadatas: List[Dict] = []
        self.tokenized_corpus: List[List[str]] = []
        self.top_k = settings.TOP_K
        self._index_loaded = False
        self.chroma_client = ChromaService(collection_name=settings.SPARSE_RAG_COLLECTION)
        self.stop_words = set()  
                    
    def _tokenize(self, text: str) -> List[str]:
        text = re.sub(r'[^a-zA-Z0-9\s]', '', text.lower())
        tokens = word_tokenize(text)
        return [w for w in tokens if w not in self.stop_words]
    
    def _load_index_from_chroma(self) -> bool:
        """Lazy-load BM25 index from ChromaDB once."""
        if self._index_loaded:
            return True

        count = self.chroma_client.get_collection_count()
        if count == 0:
            print("Warning: No documents indexed.")
            return False

        print(f"Loading {count} chunks from ChromaDB into BM25...")
        all_docs = self.chroma_client.collection.get()
        
        self.documents = all_docs["documents"]
        self.metadatas = all_docs["metadatas"]
        self.tokenized_corpus = [self._tokenize(doc) for doc in self.documents]
        self.bm25 = BM25Okapi(self.tokenized_corpus)
        self._index_loaded = True
        print("BM25 index ready.")
        return True
        
    def index_documents(self, documents: List[str], metadatas: List[Dict] = None) -> None:
        if not documents:
            print("No documents to index.")
            return
        
        self.documents = list(documents)
        self.tokenized_corpus = [self._tokenize(doc) for doc in self.documents]
        self.metadatas = metadatas if metadatas else [{"source": "ingestion"} for _ in self.documents]

        try:
            self.bm25 = BM25Okapi(self.tokenized_corpus)
            self._index_loaded = True
            
            self.chroma_client.insert_to_chroma(
                collection_name=settings.SPARSE_RAG_COLLECTION,
                documents=self.documents,
                metadatas=self.metadatas,
                ids=[f"chunk_{i}" for i in range(len(self.documents))]
            )

            print("Indexing complete.")
        except Exception as e:
            print(f"Error during indexing: {e}")
            
    def retrieve(self, query: str, keyword: str = None, where_filter: Dict = None) -> tuple[List[str], List[Dict]]:
        if not self._load_index_from_chroma():
            return [], []
        
        if self.chroma_client.get_collection_count() == 0:
            print("Warning: No documents indexed.")
            return [], []
        
        search_term = keyword if keyword else query
        
        if where_filter:
            filtered_result = self.chroma_client.collection.get(where=where_filter)
            filtered_docs = filtered_result["documents"]
            filtered_metas = filtered_result["metadatas"]
            if not filtered_docs:
                print("Warning: No documents matched the filter.")
                return [], []
            tokenized_corpus = [self._tokenize(doc) for doc in filtered_docs]
            bm25 = BM25Okapi(tokenized_corpus)
        else:
            filtered_docs = self.documents
            filtered_metas = self.metadatas
            bm25 = self.bm25
            
        
        tokenized_query = self._tokenize(search_term)
        scores = np.array(bm25.get_scores(tokenized_query))

        top_k = min(self.top_k, len(filtered_docs))
        top_indices = scores.argsort()[-top_k:][::-1]

        return [filtered_docs[i] for i in top_indices], [filtered_metas[i] for i in top_indices]
    
    def retrieve_with_keywords(self, query: str, keywords: List[str]) -> tuple[List[str], List[Dict]]:
        if not self._load_index_from_chroma():
            return [], []
        
        if self.chroma_client.get_collection_count() == 0:
            print("Warning: No documents indexed.")
            return [], []
        
        tokenized_query = self._tokenize(query)
        scores = np.array(self.bm25.get_scores(tokenized_query))

        keyword_scores = np.zeros_like(scores)
        for keyword in keywords:
            tokenized_keyword = self._tokenize(keyword)
            keyword_scores += np.array(self.bm25.get_scores(tokenized_keyword))

        combined_scores = scores + keyword_scores
        top_k = min(self.top_k, len(self.documents))
        top_indices = combined_scores.argsort()[-top_k:][::-1]

        return [self.documents[i] for i in top_indices], [self.metadatas[i] for i in top_indices]

# class HybridRAGService:
    