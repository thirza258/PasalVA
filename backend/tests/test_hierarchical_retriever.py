"""Unit tests for Hierarchical Legal Store and Indonesian Legal Tokenizer."""

from services.hierarchical_retriever import (
    HierarchicalLegalStore,
    HierarchicalNode,
    get_hierarchical_store,
)
from services.legal_tokenizer import legal_tokenize


class TestLegalTokenizer:
    def test_preserves_undang_undang(self):
        tokens = legal_tokenize("Berdasarkan Undang-Undang Nomor 13 Tahun 2003 tentang Ketenagakerjaan")
        assert any("undang-undang" in t for t in tokens)
        assert any("2003" in t for t in tokens)

    def test_preserves_pasal_and_ayat(self):
        tokens = legal_tokenize("Sebagaimana diatur dalam Pasal 28 ayat (1) huruf a UUD 1945")
        joined = " ".join(tokens)
        assert "pasal 28" in joined
        assert "ayat (1)" in joined

    def test_preserves_sebagaimana_dimaksud(self):
        tokens = legal_tokenize("Sanksi pidana sebagaimana dimaksud pada ayat (2) adalah denda")
        joined = " ".join(tokens)
        assert "sebagaimana dimaksud" in joined

    def test_empty_string(self):
        assert legal_tokenize("") == []


class TestHierarchicalLegalStore:
    def test_default_store_contains_core_instruments(self):
        store = get_hierarchical_store()
        assert len(store.nodes) >= 6
        assert "UU_13_2003:Pasal_151:Ayat_1" in store.nodes
        assert "PP_35_2021:Pasal_36:huruf_k" in store.nodes
        assert "PUTUSAN_MA_123_2021" in store.nodes

    def test_full_citation(self):
        store = get_hierarchical_store()
        node = store.get_node("UU_13_2003:Pasal_151:Ayat_1")
        assert node is not None
        cit = node.full_citation()
        assert "Ketenagakerjaan" in cit
        assert "Pasal 151" in cit
        assert "Ayat (1)" in cit

    def test_context_prompt_includes_status(self):
        store = get_hierarchical_store()
        node = store.get_node("UU_13_2003:Pasal_151:Ayat_1")
        prompt = node.context_prompt()
        assert "INSTRUMEN:" in prompt
        assert "Status Keberlakuan: BERLAKU" in prompt
        assert "Pasal 151 Ayat (1)" in prompt

    def test_search_matches_exact_pasal(self):
        store = get_hierarchical_store()
        results = store.search("bagaimana ketentuan Pasal 151 pemutusan hubungan kerja?")
        assert len(results) > 0
        top_ids = [r.doc_id for r in results]
        assert any("Pasal_151" in tid for tid in top_ids)

    def test_search_matches_mutasi(self):
        store = get_hierarchical_store()
        results = store.search("mutasi luar kota putusan mahkamah agung")
        assert len(results) > 0
        top_ids = [r.doc_id for r in results]
        assert any("PUTUSAN_MA" in tid or "PP_35_2021" in tid for tid in top_ids)

    def test_get_article_with_surroundings(self):
        store = get_hierarchical_store()
        ctx = store.get_article_with_surroundings("UU_13_2003:Pasal_151:Ayat_1")
        assert ctx is not None
        assert "Ayat (1)" in ctx
        assert "Ayat (2)" in ctx
