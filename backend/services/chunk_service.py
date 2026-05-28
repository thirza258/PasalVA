from langchain_text_splitters import RecursiveCharacterTextSplitter

class ChunkService:
    def __init__(self, chunk_size=1000, chunk_overlap=200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.text_splitter = RecursiveCharacterTextSplitter(chunk_size=self.chunk_size, chunk_overlap=self.chunk_overlap)

    def split_text(self, text: str) -> list[str]:
        text = self.clean_text(text)
        return self.text_splitter.split_text(text)
    
    def split_documents(self, documents: list[str]) -> list[str]:
        all_chunks = []
        for doc in documents:
            chunks = self.split_text(doc)
            all_chunks.extend(chunks)
        return all_chunks
    
    def clean_text(self, texts:str ) -> str:
        return texts.replace("\n", " ").strip()