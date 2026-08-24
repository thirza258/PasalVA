# PasalVA — Indonesian legal voice agent with RAG

PasalVA answers questions about Indonesian law, by text or by voice, entirely on
your own machine. Speech-to-text, retrieval, generation and speech synthesis all
run locally; the only optional network call is to the pasal.id API when the
local corpus cannot answer.

## Features

- Fully local: Whisper (STT), Ollama (LLM + embeddings), MMS-TTS (Indonesian speech)
- Hybrid retrieval — dense vectors + BM25, fused with reciprocal rank fusion
- Corrective RAG: a multilingual cross-encoder judges retrieval quality and
  falls back to a live legal API when the corpus comes up short
- Per-answer citations down to the article, with revoked/amended status flagged
- Ships with a working sample corpus, so a fresh clone answers questions immediately

## Stack

| Component | Technology |
| --- | --- |
| Backend | FastAPI |
| Frontend | React + Vite + Tailwind |
| LLM runtime | Ollama |
| LLM | Gemma 3 1B (configurable) |
| Embeddings | bge-m3, 1024-d (configurable) |
| Reranker | BAAI/bge-reranker-v2-m3 |
| Speech-to-text | Whisper Small |
| Text-to-speech | facebook/mms-tts-ind |
| Vector store | ChromaDB |
| Database | PostgreSQL (provisioned; not yet used by any route) |

## Quick start

### 1. Infrastructure

```bash
docker compose up -d          # postgres, chromadb, ollama
docker compose ps             # all three should be healthy
```

### 2. Models

```bash
ollama pull gemma3:1b
ollama pull bge-m3
```

Whisper, MMS-TTS and the reranker download themselves from Hugging Face on first
use (~2 GB total).

### 3. Backend

```bash
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                # optional; every default already works
python backend/seed/inject_data.py  # load the sample corpus

cd backend && uvicorn server:app --reload
```

- API: <http://localhost:8000>
- Docs: <http://localhost:8000/docs>
- Health: <http://localhost:8000/chat/health>

### 4. Frontend

```bash
cd frontend
npm install
npm run dev                         # http://localhost:5173
```

Vite proxies `/chat` to the backend, so no host is hardcoded anywhere.

### Everything in Docker

```bash
docker compose --profile app up -d --build   # frontend on :8080
```

## Verifying it works

```bash
curl -s localhost:8000/chat/health | python -m json.tool
# {"vector_store": "ok", "documents": 32, ...}

curl -s localhost:8000/chat/query \
  -H 'Content-Type: application/json' \
  -d '{"query": "Apa saja hak konsumen?"}' | python -m json.tool
```

The response carries `answer`, `sources` (with citations and scores),
`decision` (`correct` / `ambiguous` / `incorrect`) and `elapsed_ms`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

323 unit tests, about a second, and no torch/chromadb/ollama required.
A further 9 integration tests run against a live ChromaDB:

```bash
docker compose up -d chromadb && pip install chromadb
pytest -m integration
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
