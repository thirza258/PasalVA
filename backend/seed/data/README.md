# Corpus data

## `sample_regulations.csv` (committed)

A small starter corpus — 32 abridged provisions across nine well-known
Indonesian instruments (UUD 1945, UU Perlindungan Konsumen, UU Ketenagakerjaan,
UU ITE, UU PDP, KUHP, KUHPerdata, UU Hak Cipta, UU P3). It exists so that
`python backend/seed/inject_data.py` produces a working, searchable system on a
fresh clone, and so retrieval tests have real Indonesian legal language to work
against.

**It is abridged and paraphrased for length, and it is not authoritative.**
Enumerated sub-clauses are flattened into prose and long articles are shortened.
Do not cite it. Use it to verify the pipeline works, then replace it with a real
corpus (below).

The KUHP rows are marked `dicabut`: the new criminal code (UU 1/2023) took
effect on 2 January 2026, superseding the WvS-derived provisions. They are kept
because a corpus with a genuinely revoked instrument in it exercises the status
handling — the answer prompt is instructed to flag non-`berlaku` sources and the
UI badges them.

Indonesian legislation is not subject to copyright — UU No. 28 Tahun 2014
(Hak Cipta) Pasal 42 excludes `peraturan perundang-undangan`, court decisions,
and state documents from copyright protection. The text is therefore free to
redistribute; the abridgement is ours and is the reason it is not citable.

## Getting a real corpus

### 1. pasal.id API — the sanctioned route (recommended)

The project already integrates with it, and it returns structured articles with
citation metadata rather than PDFs.

```bash
# Register at https://pasal.id/akun and generate a personal access token.
export PASAL_API_KEY=pasal_...
python backend/seed/fetch_corpus.py --topics topics.txt --out corpus.jsonl
python backend/seed/inject_data.py --source corpus.jsonl
```

Documented limits, which `fetch_corpus.py` respects:

| Endpoint | Per minute | Per hour |
| --- | --- | --- |
| `/api/v1/search` | 60 | 360 |
| `/api/v1/laws` | 180 | 900 |
| `/api/v1/laws/{frbr_uri}` | 60 | 360 |

`/search` caps `limit` at 20. There is no bulk export — per-law markdown mirrors
are deliberately not published. CORS is restricted to an allowlist, which is why
the browser must go through this backend rather than calling pasal.id directly.

### 2. peraturan.go.id — bulk PDFs

Ditjen PP's database (~62,000 regulations) publishes PDFs at predictable paths
(`https://peraturan.go.id/files/{slug}.pdf`) and its `robots.txt` is permissive.
You will need PDF text extraction; there is no read API. Convert to the CSV/JSONL
shape below and feed it to `inject_data.py`.

### 3. peraturan.bpk.go.id — JDIH BPK

The most complete official source, but full text lives only in PDFs, and its
`robots.txt` sets `Content-Signal: ai-train=no` and blocks several named AI
crawlers by name. The signal covering retrieval (`ai-input`) is unspecified,
which the file's own preamble says "neither grants nor restricts permission".
Get an explicit decision before bulk-harvesting it.

## Input format

`inject_data.py` accepts CSV, JSON, or JSONL. One column/key holds the text —
named `text`, `content`, `concatenated`, `isi`, or `body`. Everything else in
this list becomes metadata and is what makes a retrieved passage citable:

`title`, `type`, `number`, `year`, `status`, `article`, `frbr_uri`, `source_url`

`status` should be one of `berlaku` (in force), `dicabut` (revoked), or `diubah`
(amended); the UI badges anything that is not `berlaku`, and the answer prompt
instructs the model to flag it.
