import chromadb
from chromadb.utils import embedding_functions
from core.config import get_settings
import hashlib
from typing import List, Optional, Dict

settings = get_settings()

class ChromaService:
    def __init__(self, collection_name: str):
        self.client = chromadb.HttpClient(host="localhost", port=8011)
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            embedding_function=None
        )

    def create_hash_text(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def insert_to_chroma(
        self,
        documents: List[str],
        metadatas: Optional[List[dict]] = None,
        embeddings: Optional[List[List[float]]] = None,
        ids: Optional[List[str]] = None,
    ) -> bool:
        try:
            filtered_docs = []
            filtered_meta = []
            filtered_emb = []
            filtered_ids = []

            for i, doc in enumerate(documents):
                metadata = metadatas[i] if metadatas else {}
                unique_key = metadata.get("doc_id") or self.create_hash_text(doc)

                existing = self.collection.get(where={"doc_id": unique_key})

                if existing and existing.get("ids"):
                    continue  # skip duplicate

                metadata = {**metadata, "doc_id": unique_key}
                doc_id = ids[i] if ids else unique_key

                filtered_docs.append(doc)
                filtered_meta.append(metadata)
                filtered_ids.append(doc_id)

                if embeddings:
                    filtered_emb.append(embeddings[i])

            if not filtered_docs:
                return False  # nothing inserted

            if embeddings:
                self.collection.add(
                    documents=filtered_docs,
                    metadatas=filtered_meta,
                    embeddings=filtered_emb,
                    ids=filtered_ids
                )
            else:
                self.collection.add(
                    documents=filtered_docs,
                    metadatas=filtered_meta,
                    ids=filtered_ids
                )

            return True

        except Exception as e:
            print(f"Error inserting to ChromaDB: {e}")
            return False

    def check_duplicates(self, metadata_key: str, value: str) -> bool:
        result = self.collection.get(where={metadata_key: value})
        return bool(result and result.get("ids"))
    
    def get_collection_count(self) -> int:
        try:
            return self.collection.count()
        except Exception as e:
            print(f"Error getting collection count: {e}")
            return 0
        

    
    
        
    