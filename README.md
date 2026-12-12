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
  - **Adjudicator Agent**: Synthesizes verified evidence into an 10-section structured Indonesian legal opinion with claim-level citations, citation validation, and explicit abstention.
- **Indonesian Legal RAG Benchmark (ILR-Bench)**: Evaluates retrieval quality (Recall@K, MRR), citation precision, temporal validity detection, and abstention on insufficient evidence.

---

## 🧭 PasalVA 2.0 Workspace

The frontend is a unified legal research workspace rather than a chat template:

- **Overview** — live corpus, graph, retrieval and ingestion health.
- **Legal Research** — query builder, ten-stage pipeline timeline, structured ten-section opinion, clickable citations and an evidence inspector.
- **Document Explorer** — Instrument → Chapter → Article → Paragraph navigation, filters, source provenance, version history and comparison mode.
- **Knowledge Graph** — zoom/pan, relation and domain filters, shortest path, amendment chains, node/edge provenance, demonstration-data badges.
- **Compliance** — scenario and contract-clause analysis with Critical/High/Medium/Low/Informational risk findings.
- **History** — persistent sessions with notes, projects, comparison, Markdown export and exact corpus/model snapshots.
- **Benchmark** — ILR-Bench retrieval and answer metrics, per-category results, run history, comparison and regression gates.
- **Operations** — data sources, ingestion dashboard, pipeline monitoring, model configuration and documentation.
- **Themes/accessibility** — light/dark modes, keyboard focus, responsive layout and an optional voice panel.

Every pipeline stage is independently executable and observable:

```
Input validation → Query Understanding → Issue Decomposition → Research Planning
→ Hybrid Retrieval → Hierarchical Retrieval → Graph Expansion → Evidence Fusion
→ Temporal/Legal Validity → Multi-Agent Review → Answer Synthesis
→ Deterministic Citation Validation → Guardrails (abstain if evidence is insufficient)
```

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
[Stage 7] Verified 10-Section Legal Opinion + Deterministic Citation Validation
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
OPENROUTER_MODEL=meta/muse-ember-1.1:free
OPENROUTER_FREE_MODELS=
OPENROUTER_DISCOVER_FREE_MODELS=true
OPENROUTER_FREE_MODELS_TTL_S=3600
OPENROUTER_SHUFFLE_FREE_MODELS=true
```
The backend discovers currently available `:free` models from OpenRouter (`/models`, cached for an hour) and shuffles that pool on every call. It rotates to the next free model on `429`/`400`/`404`, so a single model's rate limit or retirement does not stall the pipeline. Leave `OPENROUTER_FREE_MODELS` empty for auto-discovery, or set a comma-separated list to pin a pool. Set `OPENROUTER_SHUFFLE_FREE_MODELS=false` to pin `OPENROUTER_MODEL`; per-role overrides (`OPENROUTER_PLANNER_MODEL`, etc.) always stay pinned.
*(Note: If no API key is set, the system runs with an intelligent deterministic legal fallback for offline testing and development).*

### 2. Backend Setup & Tests

```bash
python -m venv .venv
source .venv/bin/activate            # On Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

# Run the comprehensive test suite (404+ unit & integration tests)
pytest backend/tests

# Start FastAPI backend
cd backend && uvicorn server:app --reload --port 8000
```

### 3. Administrative endpoints

Ingestion and provider-test endpoints are protected. Configure a long random key:

```env
ADMIN_API_KEY=replace-with-a-long-random-secret
```

then send it as `X-Admin-Key`, or enter it under **Pengaturan / Sumber Data** in the UI. Without a configured key those endpoints return 503 rather than opening up.

### 4. Frontend Setup

```bash
cd frontend
npm install
npm run build     # Verify production build
npm run dev       # Start development server at http://localhost:5173
```

---

## 🔌 API Endpoints

### Legal Intelligence Routes (`/legal` or `/api/v1/legal`)

- `POST /legal/analyze`: End-to-end multi-agent legal reasoning producing a 10-section structured answer, evidence inspector payload, citation validation, temporal validity audit, and a 10-stage trace.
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

The repository features 404+ comprehensive unit and regression tests covering all multi-agent stages, hierarchical retrieval, knowledge graph traversal, and tokenization without requiring any GPU or local model weights:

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
| `GET` | `/ready` | Dependency readiness, separate from liveness |
| `POST` | `/api/v1/legal/analyze` | Evidence-backed research with validated stage contracts |
| `POST` | `/api/v1/legal/plan` | Query understanding and research plan |
| `POST` | `/api/v1/legal/compliance` | Structured compliance risk analysis |
| `GET` | `/api/v1/legal/documents` | Filterable hierarchical document explorer |
| `GET` | `/api/v1/legal/graph` | Knowledge graph with provenance and validation |
| `POST` | `/api/v1/legal/benchmark/run` | Reproducible ILR-Bench run |
| `GET` | `/api/v1/history` | Persisted research sessions and projects |
| `GET` | `/api/v1/legal/overview` | Live platform statistics |
| `GET` | `/api/v1/legal/monitoring` | Pipeline, request and stage metrics |
| `POST` | `/api/v1/admin/ingestion/documents` | Versioned ingestion (requires `X-Admin-Key`) |

## Project layout

```
backend/
├── api/routes/
│   ├── legal.py              research, documents, graph, compliance, benchmark
│   ├── history.py            persistent sessions and projects
│   ├── admin.py              authenticated ingestion and provider tests
│   └── chat.py               legacy text/voice accessibility routes
├── core/
│   ├── config.py             all settings
│   ├── pipeline.py           ten-stage contracts, timeouts, fallback policy
│   ├── reliability.py        classified errors, retries, circuit breakers
│   ├── observability.py      request/execution trace store
│   ├── security.py           admin auth and rate limiting
│   └── deps.py               lazy singletons for dependency injection
├── services/
│   ├── legal_intelligence_service.py  ten-stage orchestration
│   ├── legal_agents.py       query understanding, planning, researcher, auditor/adjudicator
│   ├── evidence_assessment.py         sufficient/insufficient/conflicting
│   ├── temporal_verification.py       historical state as of research date
│   ├── citation_validator.py          deterministic post-generation validation
│   ├── answer_guardrails.py           abstention and legal-answer policy
│   ├── ingestion_service.py           versioning, parsing, SSRF-safe ingestion
│   ├── history_service.py             sessions, projects, notes, exports
│   ├── model_registry.py              role/provider/cost configuration
│   ├── benchmark_service.py           ILR-Bench persistence and regression gates
│   ├── hierarchical_retriever.py      LawRAG hierarchy and comparisons
│   ├── legal_graph.py                 provenance-aware graph + validation
│   ├── chroma_service.py              vector store
│   ├── rag_service.py                 legal dense + sparse retrievers
│   ├── pipeline_service.py            RRF fusion + reranking
│   └── speech_service.py              Whisper + MMS-TTS
├── seed/                     corpus ingestion and sample data
├── scripts/calibrate_thresholds.py
└── tests/                    404 tests (all CPU-only by default)

frontend/src/
├── App.jsx                   unified shell, themes, responsive navigation
├── pages/                    overview, research, documents, graph, compliance,
│                             history, benchmark, sources, monitoring, models,
│                             settings, documentation
├── components/layout/        sidebar, top bar, voice accessibility panel
├── components/ui/            design system primitives, markdown, icons, toasts
├── lib/api.js                the only place the backend URL appears
└── hooks/                    async data, persistence, voice, speech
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
