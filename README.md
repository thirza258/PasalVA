# PasalVA - Fully Local Indonesian Voice Agent with RAG

PasalVA is a fully local voice agent optimized for the Indonesian language. It combines Speech-to-Text (STT), Retrieval-Augmented Generation (RAG), Large Language Models (LLMs), and Text-to-Speech (TTS) into a single privacy-preserving application that can run without cloud APIs.

The system uses Indonesian law data from Pasal.id and a local vector database to provide legal question-answering capabilities while supporting both text and voice interactions.

## Features

* Fully local execution
* Indonesian Speech-to-Text using Whisper
* Retrieval-Augmented Generation (RAG)
* Indonesian legal document retrieval
* Local LLM inference through Ollama
* Indonesian Text-to-Speech
* Docker support
* PostgreSQL storage
* ChromaDB vector database

## Architecture

```text
User
│
├── Text Query
│   │
│   ▼
│ Text Input
│
└── Voice Query
    │
    ▼
Microphone
    │
    ▼
Speech-to-Text
    │
    ▼
Text Processing
    │
    ▼
Retrieve Related Laws
    │
    ▼
LLM (Ollama)
    │
    ▼
Response Text
    │
    ├── Display in UI
    │
    ▼
Text-to-Speech
    │
    ▼
Speaker Output
```

## Technology Stack

| Component       | Technology                  |
| --------------- | --------------------------- |
| Backend         | FastAPI                     |
| Frontend        | React                       |
| LLM Runtime     | Ollama                      |
| LLM Model       | Gemma 3 1B                  |
| Embedding Model | EmbeddingGemma              |
| Speech-to-Text  | Whisper Small               |
| Text-to-Speech  | Facebook MMS TTS Indonesian |
| Vector Database | ChromaDB                    |
| Database        | PostgreSQL                  |
| Deployment      | Docker                      |

---

## Prerequisites

Before running the application, install:

* Docker
* Docker Compose
* Python 3.11+
* Ollama

### Install Ollama

https://ollama.com/download

Verify installation:

```bash
ollama --version
```

---

## Download Required Models

### Ollama Models

Pull the required models:

```bash
ollama pull gemma3:1b
ollama pull embeddinggemma
```

You can change the LLM and embedding model in:

```text
backend/config.py
```

For example:

```python
LLM_MODEL = "gemma3:1b"
EMBEDDING_MODEL = "embeddinggemma"
```

---

### Whisper Model

Download:

https://huggingface.co/openai/whisper-small

---

### Cross Encoder Model

Download:

https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2

---

### Indonesian TTS Model

Download:

https://huggingface.co/facebook/mms-tts-ind

---

## Clone Repository

```bash
git clone https://github.com/thirza258/PasalVA.git
cd PasalVA
```

---

## Start Infrastructure Services

Run PostgreSQL and ChromaDB:

```bash
docker compose up -d
```

Verify containers:

```bash
docker ps
```

Expected services:

* PostgreSQL
* ChromaDB

---

## Backend Setup

Create virtual environment:

```bash
python -m venv venv
```

Activate environment:

### Windows

```bash
venv\Scripts\activate
```

### Linux / macOS

```bash
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

---

## Populate Legal Documents

Before starting the application, populate the vector database:

```bash
python backend/seed/inject_data.py
```

This script loads legal documents and generates embeddings for retrieval.

---

## Run Backend

Start the FastAPI server:

```bash
uvicorn server:app --reload
```

Default endpoint:

```text
http://localhost:8000
```

Swagger UI:

```text
http://localhost:8000/docs
```

---

## Run Frontend

Navigate to the frontend directory:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Run development server:

```bash
npm run dev
```

Default frontend URL:

```text
http://localhost:5173
```

---

## Project Structure

```text
PasalVA/
├── backend/
│   ├── api/
│   ├── services/
│   ├── rag/
│   ├── seed/
│   │   └── inject_data.py
│   └── config.py
│
├── frontend/
│
├── chroma_data/
│
├── docker-compose.yml
│
├── requirements.txt
│
└── README.md
```

---

## Configuration

You can modify the models used by the application inside:

```text
backend/config.py
```

Examples:

```python
LLM_MODEL = "gemma3:1b"
EMBEDDING_MODEL = "embeddinggemma"
WHISPER_MODEL = "small"
```

---

## References

* PasalVA Repository: https://github.com/thirza258/PasalVA
* Pasal.id API: https://pasal.id/api
* Whisper Small: https://huggingface.co/openai/whisper-small
* Facebook MMS TTS Indonesian: https://huggingface.co/facebook/mms-tts-ind
* Cross Encoder MiniLM: https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2
* Ollama: https://ollama.com

## License

This project is provided for educational and research purposes.
