# Testing

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

That is the whole setup. 404 tests run in a few seconds, with no torch,
chromadb or ollama installed.

## Why it does not need torch

The suite deliberately runs without the heavy runtime stack — no torch, no
transformers, no sentence-transformers, no chromadb, no ollama. Two things make
that possible:

**Heavy imports are inside the functions that need them.** `EvaluatorService`
imports `sentence_transformers` in its `model` property; `ChromaService` imports
`chromadb` in `__init__` only when no client was injected; `SpeechService`
imports torch and transformers in `_load_tts` / `_load_stt`. Importing a module
costs nothing.

**Nothing heavy is constructed at import time.** This was the blocker. Importing
`api.routes.chat` used to build an `AppPipeline` at module scope, which
downloaded Whisper, VITS and a cross-encoder and shelled out to `ollama pull`
before a single request arrived — and during test collection. `common/utils.py`
and `common/tooling.py` did the same with `SpeechService` and `PasalService`.

Everything now resolves through `core/deps.py` and FastAPI's `Depends`, so tests
swap in fakes:

```python
app.dependency_overrides[get_pipeline] = lambda: fake_pipeline
app.dependency_overrides[get_speech_service] = lambda: fake_speech
```

`conftest.py` installs a stub for `torch` — and only for `torch`, and only when
the real package is genuinely absent, so a full install exercises the real thing.

## The fakes are behavioural

`tests/fakes.py` holds hand-written doubles rather than `MagicMock`, because a
mock that accepts anything cannot catch the class of bug this codebase had. They
enforce the same invariants as the real services:

| Fake | Enforces |
| --- | --- |
| `FakeChromaCollection` | dimension agreement, duplicate-id rejection on `add`, upsert-replaces semantics, aligned payload lengths |
| `FakeOllamaEmbedClient` | deterministic vectors so similar strings retrieve together; can be told to fail a specific batch |
| `FakeCrossEncoder` | lexical-overlap scoring, and a `raw_logits` mode matching real reranker output |
| `FakeChatModel` | structured-output success and failure paths |
| `FakePasalService` | the documented `/search` response shape, including nullable `best_passage` |

`FakeChromaCollection` raising on a dimension mismatch is what makes
`test_dimension_mismatch_fails_loudly` mean something.

## Layout

| File | Covers |
| --- | --- |
| `test_chroma_service.py` | writes, dedup, batching, dimension guards |
| `test_embedding_service.py` | batch alignment, dimension drift, prefixes |
| `test_rag_service.py` | dense + BM25 retrieval, citations |
| `test_evaluator_service.py` | CRAG verdicts, score normalisation, refinement |
| `test_pipeline_service.py` | RRF fusion, degraded-retriever paths |
| `test_app_pipeline.py` | orchestration, live fallback, health |
| `test_api.py` | HTTP contracts and validation |
| `test_speech_service.py` | number-to-words, TTS chunking, lazy loading |
| `test_pasal_service.py` | API client and response shaping |
| `test_llm_service.py` | prompting, keyword extraction |
| `test_seed.py` | corpus loading and chunking |
| `test_text.py` | Indonesian tokenization and sentence splitting |
| `test_utils.py` | the path/bytes helpers behind `/chat/voice` |
| `test_calibration.py` | threshold recommendations |
| `test_fetch_corpus.py` | pasal.id corpus fetching and rate limiting |
| `test_tooling.py` | LangChain tool wrappers |
| `test_integration_chroma.py` | the real ChromaDB server (`-m integration`) |
| `test_heavy_models.py` | the real reranker (`-m heavy`) |
| `test_platform_services.py` | stage contracts/fallbacks, temporal verification, citation validation, CRAG assessment, guardrails, ingestion versioning, history, admin auth and API surface |

Tests that pin a specific past defect say so in their docstring, starting with
"Regression:". Those are the ones worth reading first — each corresponds to a
bug that shipped.

## Markers

```bash
pytest                  # 404 unit tests, no heavy deps
pytest -m integration   # 9 tests against a live ChromaDB
pytest -m heavy         # 4 tests against the real reranker
pytest --cov=backend    # coverage
```

The benchmark/regression tier can be run before deployment:

```bash
python backend/scripts/check_benchmark_regression.py
```

It persists each run with dataset/corpus/model/git metadata and exits non-zero
when a critical metric regresses beyond its threshold.

The integration tier is worth running at least once after any change to the
write path:

```bash
docker compose up -d chromadb
pip install chromadb
pytest -m integration
```

It exercises `ChromaService` against a real server, which is where the original
bug lived: `insert_to_chroma(collection_name=...)` raised `TypeError` only
against the real client, and a bare `except` swallowed it. No fake would have
caught that — these tests would have.

The `heavy` tier loads `RERANKER_MODEL` for real and asserts what the unit tests
can only assume: that the model loads through `sentence_transformers.CrossEncoder`
(its card documents `FlagReranker` instead), that it emits raw logits needing the
sigmoid `score_docs` applies, and that it separates on-topic from off-topic
Indonesian legal text by a wide enough margin for the default thresholds to mean
something.

```bash
pip install -r requirements.txt   # ~2 GB, plus a ~2 GB model download
pytest -m heavy                   # ~5 min on CPU, mostly the first download
```

All four pass against `BAAI/bge-reranker-v2-m3` on CPU (torch 2.13,
sentence-transformers 6.0, Python 3.14): it loads through `CrossEncoder`, emits
logits, separates the on-topic Indonesian passage from the off-topic one by
more than 0.3, and the shipped `0.55` / `0.20` thresholds classify that pair as
`correct` / `incorrect`.

Both marked tiers are deselected by default and are registered in
`pyproject.toml` under `--strict-markers`, so a typo in a marker name fails
loudly instead of silently selecting nothing.
