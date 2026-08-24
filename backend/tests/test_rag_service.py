"""Dense and sparse retrieval."""

from __future__ import annotations

from services.rag_service import RetrievalResult
from tests.conftest import SAMPLE_DOCS, SAMPLE_METAS


class TestRetrievalResult:
    def test_citation_renders_available_metadata(self):
        result = RetrievalResult(
            document="teks",
            metadata={"title": "UU Perlindungan Konsumen", "type": "UU", "year": 1999},
        )
        assert "UU Perlindungan Konsumen" in result.citation()
        assert "1999" in result.citation()

    def test_citation_degrades_gracefully(self):
        assert RetrievalResult(document="teks").citation() == "sumber tidak diketahui"

    def test_doc_id_falls_back_to_content_hash(self):
        result = RetrievalResult(document="teks")
        assert len(result.doc_id) == 64

    def test_doc_id_prefers_stored_metadata(self):
        result = RetrievalResult(document="teks", metadata={"doc_id": "abc"})
        assert result.doc_id == "abc"


class TestDenseRetrieval:
    def test_indexing_actually_writes(self, dense_service):
        written = dense_service.index_documents(SAMPLE_DOCS, SAMPLE_METAS)
        assert written == len(SAMPLE_DOCS)
        assert dense_service.chroma_client.get_collection_count() == len(SAMPLE_DOCS)

    def test_populate_is_an_alias_for_index_documents(self, dense_service):
        dense_service.populate(documents=["satu"], metadatas=[{"a": 1}])
        assert dense_service.chroma_client.get_collection_count() == 1

    def test_empty_collection_returns_nothing(self, dense_service):
        assert dense_service.retrieve("apa saja") == []

    def test_retrieval_returns_results_with_metadata_attached(self, seeded_dense):
        results = seeded_dense.retrieve("konsumen berhak atas keamanan")

        assert results
        assert all(isinstance(r, RetrievalResult) for r in results)
        assert all(r.metadata.get("title") for r in results)
        assert all(r.source == "dense" for r in results)

    def test_scores_are_higher_is_better(self, seeded_dense):
        """Chroma returns a distance; every retriever here must report a score."""
        results = seeded_dense.retrieve("konsumen")
        scores = [r.score for r in results]
        assert scores == sorted(scores, reverse=True)
        assert all(s > 0 for s in scores)

    def test_k_limits_the_result_count(self, seeded_dense):
        assert len(seeded_dense.retrieve("hukum", k=2)) == 2

    def test_blank_documents_are_not_indexed(self, dense_service):
        assert dense_service.index_documents(["", "   ", "nyata"]) == 1

    def test_metadata_and_documents_stay_aligned(self, seeded_dense):
        """Regression: documents and metadatas travelled as separate lists and
        were filtered independently, so a doc could inherit another's source."""
        for result in seeded_dense.retrieve("konsumen barang jasa"):
            idx = SAMPLE_DOCS.index(result.document)
            assert result.metadata["title"] == SAMPLE_METAS[idx]["title"]


class TestSparseRetrieval:
    def test_empty_collection_returns_nothing(self, sparse_service):
        assert sparse_service.retrieve("apa saja") == []

    def test_bm25_finds_a_lexical_match(self, seeded_dense, sparse_service):
        results = sparse_service.retrieve("konsumen")
        assert results
        assert "Konsumen" in results[0].document

    def test_zero_scoring_documents_are_excluded(self, seeded_dense, sparse_service):
        """A zero BM25 score means no query term occurs in the document; the old
        implementation padded the candidate list with those anyway."""
        results = sparse_service.retrieve("konsumen")
        assert all(r.score > 0 for r in results)
        assert len(results) < len(SAMPLE_DOCS)

    def test_nonsense_query_matches_nothing(self, seeded_dense, sparse_service):
        assert sparse_service.retrieve("zzzqqq xxyy") == []

    def test_keywords_augment_rather_than_replace_the_query(
        self, seeded_dense, sparse_service
    ):
        """Regression: `search_term = keyword if keyword else query` threw the
        user's actual question away whenever keyword extraction returned
        anything at all."""
        both = sparse_service.retrieve("komputer", keywords=["konsumen"])
        documents = [r.document for r in both]

        assert any("komputer" in d for d in documents)
        assert any("Konsumen" in d for d in documents)

    def test_index_refreshes_when_the_corpus_grows(self, dense_service, sparse_service):
        """Regression: `_index_loaded` was set once and never invalidated, so
        anything ingested after the first query was invisible to BM25 forever."""
        dense_service.index_documents(["dokumen pertama tentang pajak"])
        assert len(sparse_service.retrieve("pajak")) == 1

        dense_service.index_documents(["dokumen kedua tentang pajak daerah"])
        assert len(sparse_service.retrieve("pajak")) == 2

    def test_hyphenated_query_matches_hyphenated_corpus(self, dense_service, sparse_service):
        dense_service.index_documents(
            ["Undang-Undang tentang perlindungan data pribadi"]
        )
        assert sparse_service.retrieve("undang-undang")

    def test_retrieve_with_keywords_delegates(self, seeded_dense, sparse_service):
        assert sparse_service.retrieve_with_keywords("hukum", ["konsumen"])

    def test_index_documents_marks_the_index_stale(self, sparse_service):
        sparse_service.index_documents(["baru"])
        assert sparse_service._indexed_count == -1


class TestCitationFormat:
    def test_full_citation_reads_naturally(self):
        result = RetrievalResult(
            document="teks",
            metadata={
                "title": "UU Perlindungan Konsumen",
                "type": "UU",
                "number": "8",
                "year": 1999,
                "article": "Pasal 4",
                "status": "berlaku",
            },
        )
        assert result.citation() == (
            "UU Perlindungan Konsumen · UU 8/1999 · Pasal 4 · berlaku"
        )

    def test_partial_metadata_still_cites(self):
        result = RetrievalResult(document="teks", metadata={"type": "UUD", "year": 1945})
        assert result.citation() == "UUD 1945"

    def test_the_article_is_included_when_known(self):
        """The pasal number is the part a lawyer actually needs; the old code
        never captured it from the API response at all."""
        result = RetrievalResult(document="t", metadata={"title": "UU ITE", "article": "Pasal 27"})
        assert "Pasal 27" in result.citation()

    def test_revoked_status_is_surfaced(self):
        result = RetrievalResult(document="t", metadata={"title": "UU X", "status": "dicabut"})
        assert "dicabut" in result.citation()


class TestBlankDocumentHandling:
    """Filtering blank documents must drop their metadata too, or the two lists
    end up different lengths and the vector store rejects the whole batch."""

    def test_blank_documents_and_their_metadata_are_dropped_together(self, dense_service):
        written = dense_service.index_documents(
            ["", "dokumen nyata", "   "],
            [{"title": "A"}, {"title": "B"}, {"title": "C"}],
        )

        assert written == 1
        stored = dense_service.chroma_client.get_all()
        assert stored["documents"] == ["dokumen nyata"]
        assert stored["metadatas"][0]["title"] == "B"

    def test_the_same_holds_for_the_sparse_index(self, sparse_service):
        written = sparse_service.index_documents(
            ["", "dokumen nyata tentang konsumen"], [{"title": "A"}, {"title": "B"}]
        )

        assert written == 1
        assert sparse_service.retrieve("konsumen")[0].metadata["title"] == "B"

    def test_an_all_blank_batch_is_a_no_op(self, dense_service):
        assert dense_service.index_documents(["", "  "], [{"a": 1}, {"a": 2}]) == 0

    def test_metadata_is_optional(self, dense_service):
        assert dense_service.index_documents(["", "nyata"]) == 1

    def test_placeholder_numbers_are_not_rendered(self):
        """"-" is the conventional "no number" placeholder (the UUD has none);
        rendering it produces "UUD -/1945"."""
        result = RetrievalResult(
            document="t", metadata={"type": "UUD", "number": "-", "year": 1945}
        )
        assert result.citation() == "UUD 1945"
