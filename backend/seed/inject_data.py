import gc

import chromadb
import ollama
import pandas as pd
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


# ── Config ───────────────────────────────────────────────

CHROMA_HOST = "localhost"
CHROMA_PORT = 8011

FILE_PATH = BASE_DIR / "data" / "regulation.csv"
COLLECTION = "pasal_dense_rag"

TEXT_COLUMN = "concatenated"

CHUNK_SIZE = 500
CHUNK_OVERLAP = 100


def main():

    ollama_client = ollama.Client(
        host="http://localhost:11434"
    )

    chroma_client = chromadb.HttpClient(
        host=CHROMA_HOST,
        port=CHROMA_PORT
    )

    collection = chroma_client.get_or_create_collection(
        name=COLLECTION
    )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )

    df = pd.read_csv(FILE_PATH)

    all_documents = []

    for text in df[TEXT_COLUMN].fillna(""):

        chunks = splitter.split_text(str(text))

        all_documents.extend(chunks)

    print(f"Total chunks: {len(all_documents)}")

    BATCH_SIZE = 1000

    for start in range(0, len(all_documents), BATCH_SIZE):

        docs = all_documents[start:start+BATCH_SIZE]

        response = ollama_client.embed(
            model="embeddinggemma",
            input=docs
        )

        collection.add(
            ids=[str(i) for i in range(start, start + len(docs))],
            documents=docs,
            embeddings=response["embeddings"]
        )



    gc.collect()


if __name__ == "__main__":
    main()