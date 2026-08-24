# The retrieval pipeline

## Shape

```
query
  │
  ├─► keyword extraction (LLM, structured output; falls back to query terms)
  │
  ├─► dense retrieval    ─┐  CANDIDATE_K=20 vectors from ChromaDB
  ├─► sparse retrieval   ─┤  CANDIDATE_K=20 BM25 hits over the same chunks
  │                       │
  ▼                       ▼
  reciprocal rank fusion (RRF, k=60)
  │
  ▼
  cross-encoder evaluator ── scores each candidate in [0, 1]
  │
  ├── best ≥ upper_threshold ──► "correct"    → answer from the corpus
  ├── best ≥ lower_threshold ──► "ambiguous"  → strip irrelevant sentences, then answer
  └── otherwise              ──► "incorrect"  → fetch from pasal.id, re-retrieve, re-evaluate
  │
  ▼
  answer with per-source citations
```

This is Corrective RAG (Yan et al., 2024) over a hybrid retriever.

## Why each piece is the way it is

### One embedding model, asserted

`DENSE_EMBEDDING_MODEL` is read by both `seed/inject_data.py` and the query
path. They previously disagreed — the seeder used `embeddinggemma` (768-d) and
the query path `Qwen/Qwen3-Embedding-0.6B` (a Hugging Face repo id Ollama cannot
resolve at all) — against one collection. Nothing errored; the collection simply
could never be searched.

`EmbeddingService` now checks every vector against `EMBEDDING_DIM` and raises if
they disagree, and `ChromaService` re-checks before writing. Changing the model
means changing the dimension and re-seeding:

```bash
python backend/seed/inject_data.py --reset
```

Use the **Ollama tag**, not a Hugging Face repo id:

| Tag | Dim | Context | Notes |
| --- | --- | --- | --- |
| `bge-m3` | 1024 | 8192 | default; multilingual, good Indonesian |
| `snowflake-arctic-embed2` | 1024 | 8192 | lists `id` explicitly |
| `qwen3-embedding:0.6b` | 1024 | 32768 | longest context |
| `embeddinggemma` | 768 | 2048 | smallest (622 MB) |

Beware the bare `:latest` tags: `qwen3-embedding` alone resolves to the 8B/4.7 GB
build, and `granite-embedding` alone to a 384-d English-only model.

### Candidate depth matters more than `k`

RRF is `score(d) = Σ 1/(k + rank(d))`, rank 1-based, summed only over lists the
document appears in. With `k=60` and only 5 candidates per retriever the score
spread across a whole list is 6%, so rank position is nearly irrelevant and
"appeared in both lists" decides everything. `CANDIDATE_K=20` gives the fusion
and the reranker something to work with; `TOP_K=5` is what reaches the model.

`k=60` is the value from Cormack et al. 2009, where it was fixed in a pilot and
described as "near-optimal, but the choice was not critical". Not worth tuning.

### BM25 reads the dense collection

There is no separate sparse collection. One existed in config, but nothing ever
wrote to it, so the sparse half of the hybrid retriever always returned nothing.
`rank_bm25` has no incremental indexing, so the index is rebuilt whenever the
collection's document count changes — cheap at this corpus size, and it fixes
the old behaviour where anything ingested after the first query stayed invisible
to BM25 for the life of the process.

Tokenization keeps hyphens. Indonesian marks plurals and many fixed terms by
reduplication — `undang-undang`, `hak-hak`, `perundang-undangan` — and the old
`[^a-zA-Z0-9\s]` filter deleted the hyphen, turning the most common word in a
legal corpus into `undangundang`. It also deleted every non-ASCII letter.

A document is kept only if it shares a term with the query. Testing the BM25
score's sign instead would be wrong: IDF goes negative for terms present in most
of the corpus, so on a small collection genuine matches score below zero.

### The reranker must be multilingual

`cross-encoder/ms-marco-MiniLM-L-6-v2` is English-only and scores close to noise
on Indonesian legal text. The default is now `BAAI/bge-reranker-v2-m3`
(Apache-2.0, 568M params, multilingual via the bge-m3 lineage).

It returns **raw logits**, roughly −6 to +6. `EvaluatorService.score_docs`
applies a sigmoid only when it sees values outside `[0, 1]`, so checkpoints that
already emit probabilities pass through untouched. `pytest -m heavy` verifies
this against the real model, along with the fact that it separates on-topic from
off-topic Indonesian legal text by a margin wide enough for the shipped
thresholds to mean something.

On a CPU-only host, 568M params over 20 candidates costs a noticeable second or
two per query. To trade quality for latency, set
`RERANKER_MODEL=cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (100M params,
Apache-2.0, trained on mMARCO) — confirm its Indonesian performance on your own
queries before relying on it.

## Calibrating the thresholds

`upper_threshold` and `lower_threshold` shipped as `0.0`. Since scores are
sigmoid-normalised into `(0, 1)`, every document scored above the upper bound,
the verdict was unconditionally `"correct"`, and the corrective branch was dead
code.

The current defaults — `0.55` / `0.20` — are **starting points, not calibrated
values**. A cross-encoder's score distribution shifts with the corpus, the
language and the checkpoint, so there is no defensible universal number. Measure
yours:

```bash
# questions your corpus covers, one per line
cat > relevant.txt <<'EOF'
Apa saja hak konsumen menurut undang-undang?
Berapa jam kerja maksimal dalam seminggu?
Apa syarat sahnya suatu perjanjian?
EOF

# questions it does not cover
cat > irrelevant.txt <<'EOF'
Bagaimana cara memasak rendang?
Siapa pemenang piala dunia 2022?
EOF

python backend/scripts/calibrate_thresholds.py \
    --relevant relevant.txt --irrelevant irrelevant.txt
```

It prints both score distributions and recommends thresholds, along with how
many queries each choice would misclassify. If it reports that the distributions
overlap, the reranker is not discriminating on your corpus — check that
`RERANKER_MODEL` is multilingual before touching the numbers.

## Verdicts

| Verdict | Condition | What happens |
| --- | --- | --- |
| `correct` | best ≥ `upper_threshold` | Answer directly from the retrieved chunks. |
| `ambiguous` | best ≥ `lower_threshold` | Sentence-level refinement first: each chunk is split, scored against the query, and recomposed from the strips above `strip_threshold`. Citations are preserved per chunk. |
| `incorrect` | below both | Fetch from pasal.id (if `PASAL_API_KEY` is set), ingest, retrieve and evaluate once more. If that still fails, say so rather than answering. |

`evaluate()` always returns an `Evaluation`. It previously returned a 4-tuple for
empty input and a bare string otherwise, which let the caller fall through both
branches into an `UnboundLocalError`.

Live top-ups are memoised per search term for the life of the process. The old
code called `_ensure_populated` once per query *and* once per extracted keyword,
each behind a 0.5s throttle, on every single request.

## Citations

Every chunk carries `title`, `type`, `number`, `year`, `status`, `article` and
`frbr_uri` through retrieval, fusion, reranking and refinement, because a
`RetrievalResult` holds its own metadata. Documents and metadata used to travel
as parallel lists filtered independently, so a passage could inherit another
document's source.

The prompt renders them as `[1] Sumber: UU Perlindungan Konsumen · UU 8/1999 ·
Pasal 4 · berlaku`, and instructs the model to cite each claim and to flag any
regulation whose status is not `berlaku`.

## References

- Yan et al., *Corrective Retrieval Augmented Generation*, 2024 — the
  correct/ambiguous/incorrect evaluator and the knowledge-refinement step.
- Cormack, Clarke & Buettcher, *Reciprocal Rank Fusion Outperforms Condorcet and
  Individual Rank Learning Methods*, SIGIR 2009 — the fusion formula and `k=60`.
- pasal.id API documentation — <https://pasal.id/en/api.md>
