# PasalVA — Indonesian Legal Intelligence Assistant

PasalVA is an **Indonesian Legal Intelligence System** powered by LLM orchestration (featuring OpenRouter free models, local Ollama, or API providers), **LawRAG-style hierarchical legal retrieval**, **LegalGraphRAG multi-agent reasoning & verification**, and a dedicated Indonesian Legal RAG Benchmark.

The voice assistant interface remains available as an optional accessibility tool, while the primary system functions as a comprehensive legal research and compliance workbench for Indonesian law.

---

## 🏛️ Key Capabilities

- **Legal Query Understanding & Planning**: Decomposes complex queries in natural Indonesian into intent, legal domain, entities, temporal context (`as_of_date`), and research subqueries.
- **Multi-Channel Retrieval**:
  - **Dense semantic retrieval**: Multilingual embeddings over legal provisions.
  - **Sparse lexical retrieval (BM25)**: Legal-aware tokenization preserving exact statutory phrases (`Undang-Undang`, `Peraturan Pemerintah`, `Pasal 28`, `Ayat (2)`, `jo.`, `KUHP`).
  - **Hierarchical retrieval (LawRAG)**: Retains complete statutory hierarchy: `Instrument (UU/PP/Putusan)` → `Chapter (BAB)` → `Article (Pasal)` → `Paragraph (Ayat/Huruf)` with parent context.
  - **Legal Knowledge Graph (LegalGraphRAG)**: Tracks relationships (`AMENDS`, `REPEALS`, `IMPLEMENTS`, `INTERPRETS`, `REFERENCES`) between laws, amendments, regulations, and Supreme Court (*Mahkamah Agung*) decisions.
- **Evidence Verification & Conflict Detection**: Multi-dimensional audit assessing relevance, official source authority, temporal validity, and statutory conflicts (Lex Posterior, Lex Superior, Lex Specialis).
- **Multi-Agent Reasoning**:
  - **Researcher Agent**: Gathers statutory provisions, implementing regulations, and precedents.
  - **Auditor Agent**: Checks citations, confirms amendment/revocation status, flags unsupported claims.
  - **Adjudicator Agent**: Synthesizes verified evidence into an 8-part structured Indonesian legal opinion with claim-level citations.
- **Indonesian Legal RAG Benchmark (ILR-Bench)**: Evaluates retrieval quality (Recall@K, MRR), citation precision, temporal validity detection, and abstention on insufficient evidence.

---

## 🏗️ Architecture

```
User Legal Question
        │
        ▼
[Stage 1] Legal Query Understanding (Intent, Domain, Temporal Date, Issues)
        │
        ▼
[Stage 2] Legal Research Planner (Decomposition into Subtasks & Strategies)
        │
        ├──────────────────────┬──────────────────────┐
        ▼                      ▼                      ▼
  Dense Retrieval        BM25 (Legal)          Hierarchical & Graph
  (Semantic Match)       (Statutory Phrases)   (UU -> PP -> Putusan)
        │                      │                      │
        └──────────────────────┼──────────────────────┘
                               ▼
[Stage 4] Evidence Fusion & Multi-Factor Reranking
                               │
                               ▼
[Stage 5] Multi-Dimensional Verification (Temporal Validity & Lex Conflicts)
                               │
                               ▼
[Stage 6] Multi-Agent Reasoning: Researcher ➔ Auditor ➔ Adjudicator
                               │
                               ▼
[Stage 7] Verified 8-Part Legal Opinion with Claim-Level Citations
```

---

## ⚙️ Stack

| Component | Technology | Role |
| --- | --- | --- |
| **Backend** | FastAPI + Uvicorn | High-performance asynchronous API |
| **Frontend** | React 19 + Vite + Tailwind CSS | Modern legal research workbench & graph explorer |
| **LLM Orchestrator** | OpenRouter (Free Models) / Ollama | Multi-agent reasoning (`meta-llama/llama-3.3-70b-instruct:free`) |
| **Hierarchical Engine** | LawRAG-style Store | Full parent context retention for articles & paragraphs |
| **Knowledge Graph** | Indonesian Legal KG Engine | Amends, repeals, implements, and interprets edges |
| **Retrieval** | Dense + Sparse (BM25 Legal) | Multi-channel statutory retrieval & RRF fusion |
| **Reranker** | BAAI/bge-reranker-v2-m3 | Cross-encoder evidence scoring |
| **Speech (Optional)** | Whisper Small + MMS-TTS | Voice accessibility modal |
| **Benchmark** | ILR-Bench (RAG evaluation) | Empirical evaluation suite |

---

## 🚀 Quick Start

### 1. Environment Configuration

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

To use OpenRouter free models for orchestration, set your key in `.env`:
```env
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=your_openrouter_key_here
OPENROUTER_MODEL=meta-llama/llama-3.3-70b-instruct:free
```
*(Note: If no API key is set, the system runs with an intelligent deterministic legal fallback for offline testing and development).*

### 2. Backend Setup & Tests

```bash
python -m venv .venv
source .venv/bin/activate            # On Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

# Run the comprehensive test suite (368+ unit & integration tests)
pytest backend/tests

# Start FastAPI backend
cd backend && uvicorn server:app --reload --port 8000
```

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run build     # Verify production build
npm run dev       # Start development server at http://localhost:5173
```

---

## 🔌 API Endpoints

### Legal Intelligence Routes (`/legal` or `/api/v1/legal`)

- `POST /legal/analyze`: End-to-end multi-agent legal reasoning producing an 8-part structured answer, claim citations, temporal validity audit, and stage-by-stage agent trace.
- `POST /legal/plan`: Query understanding and subtask research plan.
- `GET /legal/graph`: Indonesian Legal Knowledge Graph nodes, edges, and statistics for interactive visualization.
- `GET /legal/documents`: Hierarchical statutory browser (laws, chapters, articles, paragraphs, status badges).
- `POST /legal/compliance`: Evaluates factual scenarios and contract clauses for compliance and legal risk.
- `POST /legal/benchmark/run`: Runs the Indonesian Legal RAG Benchmark (ILR-Bench) and returns Recall@K, Precision@K, MRR, Temporal Accuracy, and Faithfulness scores.

### Legacy / Voice Routes (`/chat`)

- `POST /chat/query`: Standard single-turn legal query.
- `POST /chat/voice`: Speech-to-text audio upload and spoken reply.
- `POST /chat/tts`: Text-to-speech synthesis.
- `GET /health`: System liveness and health probe.

---

## 🐳 Docker Deployment (LLM-Only Mode)

PasalVA is configured to deploy out-of-the-box in **LLM-Only mode** using lightweight images (no multi-gigabyte local PyTorch/TorchAudio/Whisper downloads):

```bash
# 1. Provide OpenRouter credentials in .env (or leave blank for deterministic mock mode)
cp .env.example .env

# 2. Build and launch services in background
docker compose up -d --build
```

### Accessing the Services

- **Web Workbench (Frontend)**: [http://localhost:5190](http://localhost:5190)
- **FastAPI API & Docs (Backend)**: [http://localhost:8050](http://localhost:8050) / [http://localhost:8050/docs](http://localhost:8050/docs)

### Verifying Docker Deployment

```bash
# 1. Health check
curl -s http://localhost:8050/health

# 2. Test Legal Analysis Endpoint
curl -s -X POST http://localhost:8050/legal/analyze \
  -H "Content-Type: application/json" \
  -d '{"query": "Apakah perusahaan boleh melakukan PHK terhadap karyawan yang menolak mutasi ke luar kota?"}'

# 3. Run Benchmark (ILR-Bench)
curl -s -X POST http://localhost:8050/legal/benchmark/run
```

*(Optional) If you ever want to run local heavy neural models (Ollama, ChromaDB, Postgres):*
```bash
docker compose --profile local-heavy up -d --build
```

---

## 🧪 Testing

The repository features 368+ comprehensive unit and regression tests covering all multi-agent stages, hierarchical retrieval, knowledge graph traversal, and tokenization without requiring any GPU or local model weights:

```bash
pytest backend/tests
```

See [docs/testing.md](docs/testing.md).

## Using a real corpus

The bundled `backend/seed/data/sample_regulations.csv` is 32 abridged provisions
meant to prove the pipeline works. It is **not authoritative — do not cite it**.

For real data, the sanctioned route is the pasal.id API (free self-serve token
at <https://pasal.id/akun>):

```bash
export PASAL_API_KEY=pasal_...
python backend/seed/fetch_corpus.py --out corpus.jsonl --full
python backend/seed/inject_data.py --source corpus.jsonl
```

Bulk alternatives, their formats and their licensing are covered in
[backend/seed/data/README.md](backend/seed/data/README.md). Indonesian
legislation carries no copyright — UU 28/2014 (Hak Cipta) Pasal 42 excludes
`peraturan perundang-undangan` from protection.

Any CSV/JSON/JSONL works, as long as one column holds the text:

```csv
title,type,number,year,status,article,text
UU Perlindungan Konsumen,UU,8,1999,berlaku,Pasal 4,"Hak konsumen adalah..."
```

## Configuration

Everything lives in `backend/core/config.py` and can be overridden through the
environment or `.env`. See [`.env.example`](.env.example) for the full list.

The settings worth knowing about:

| Setting | Default | Notes |
| --- | --- | --- |
| `DENSE_EMBEDDING_MODEL` | `bge-m3` | An **Ollama tag**, not a Hugging Face repo id |
| `EMBEDDING_DIM` | `1024` | Must match the model; a mismatch fails loudly |
| `CANDIDATE_K` | `20` | Candidates per retriever before fusion |
| `TOP_K` | `5` | Chunks that reach the LLM |
| `RERANKER_MODEL` | `BAAI/bge-reranker-v2-m3` | Must be multilingual |
| `upper_threshold` / `lower_threshold` | `0.55` / `0.20` | Calibrate against your corpus |
| `PASAL_API_KEY` | *(empty)* | Without it, answers come from the local corpus only |

Changing the embedding model means changing `EMBEDDING_DIM` and re-seeding:

```bash
python backend/seed/inject_data.py --reset
```

Thresholds are starting points, not tuned values. To measure your own:

```bash
python backend/scripts/calibrate_thresholds.py \
    --relevant relevant.txt --irrelevant irrelevant.txt
```

## How retrieval works

```
query → keywords → dense + BM25 → RRF fusion → cross-encoder verdict
                                                      │
              correct ──► answer from corpus ─────────┤
            ambiguous ──► strip irrelevant sentences ─┤
            incorrect ──► fetch from pasal.id, retry ─┘
```

Full explanation, including why each parameter is what it is, in
[docs/rag.md](docs/rag.md).

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/chat/query` | Ask a question as text |
| `POST` | `/chat/voice` | Upload audio; returns transcript, answer and spoken reply |
| `POST` | `/chat/tts` | Synthesize Indonesian speech from text |
| `GET` | `/chat/health` | Vector store, model and API-key status |
| `GET` | `/health` | Liveness probe (does not construct the pipeline) |

## Project layout

```
backend/
├── api/routes/chat.py        HTTP endpoints
├── core/
│   ├── config.py             all settings
│   ├── deps.py               lazy singletons for dependency injection
│   └── app_pipeline.py       retrieve → evaluate → correct → generate
├── services/
│   ├── chroma_service.py     vector store
│   ├── embedding_service.py  the one place vectors are produced
│   ├── rag_service.py        dense + sparse retrievers
│   ├── pipeline_service.py   RRF fusion + reranking
│   ├── evaluator_service.py  CRAG verdicts
│   ├── llm_service.py        prompting and generation
│   ├── pasal_service.py      pasal.id API client
│   └── speech_service.py     Whisper + MMS-TTS
├── seed/
│   ├── inject_data.py        corpus ingestion
│   ├── fetch_corpus.py       build a corpus from pasal.id
│   └── data/                 bundled sample corpus
├── scripts/calibrate_thresholds.py
└── tests/                    336 tests (323 need no heavy deps)

frontend/src/
├── lib/api.js                the only place the backend URL appears
├── hooks/                    useChat, useVoiceAgent, useSpeechSynthesis
└── component/Chatbot/
```

## Troubleshooting

**`/chat/health` reports `"vector_store": "empty"`** — run
`python backend/seed/inject_data.py`.

**Answers are always "informasi tidak tersedia"** — either the corpus is empty,
or the embedding model that seeded it differs from the one querying it. Re-seed
with `--reset` after checking `DENSE_EMBEDDING_MODEL`.

**`Embedding dimension X != expected Y`** — working as intended: the collection
was built with a different model. Set `EMBEDDING_DIM=X` and re-seed with
`--reset`.

**`Ollama returned no embeddings`** — the model is not pulled.
`ollama pull bge-m3`. Note that Ollama tags are not Hugging Face repo ids.

**First request is very slow** — Whisper, MMS-TTS and the reranker load on first
use. Subsequent requests are fast; in Docker the `hf_models` volume keeps them
across restarts.

## References

- [pasal.id API](https://pasal.id/en/api.md) · [peraturan.go.id](https://peraturan.go.id) · [JDIH BPK](https://peraturan.bpk.go.id)
- [Whisper Small](https://huggingface.co/openai/whisper-small) · [MMS-TTS Indonesian](https://huggingface.co/facebook/mms-tts-ind) · [bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) · [bge-m3](https://ollama.com/library/bge-m3)
- Yan et al., *Corrective Retrieval Augmented Generation*, 2024
- Cormack et al., *Reciprocal Rank Fusion*, SIGIR 2009

## License

Provided for educational and research purposes. Answers are not legal advice.
