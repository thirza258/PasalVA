"""LLM service: prompting, keyword extraction, and failure containment."""

from __future__ import annotations

from services.llm_service import (
    GENERATION_FAILED,
    NO_ANSWER,
    LLMService,
    format_context,
)
from services.rag_service import RetrievalResult
from tests.fakes import FakeChatModel


class TestFormatContext:
    def test_each_chunk_is_numbered_and_cited(self):
        context = format_context(
            [
                RetrievalResult(document="teks satu", metadata={"title": "UU A"}),
                RetrievalResult(document="teks dua", metadata={"title": "UU B"}),
            ]
        )
        assert "[1] Sumber: UU A" in context
        assert "[2] Sumber: UU B" in context

    def test_empty_input(self):
        assert format_context([]) == ""


class TestKeywordExtraction:
    def test_uses_the_structured_output(self, llm_service):
        assert llm_service.get_keyword_from_query("hak konsumen") == ["konsumen", "hak"]

    def test_falls_back_to_query_terms_when_the_model_cannot_comply(self):
        """A 1B local model frequently fails to emit valid structured output;
        the sparse retriever should still get something to work with."""
        service = LLMService(model=FakeChatModel(structured_fail=True))
        keywords = service.get_keyword_from_query("perlindungan konsumen barang")

        assert "perlindungan" in keywords
        assert "konsumen" in keywords

    def test_stopwords_are_not_returned_as_keywords(self):
        service = LLMService(model=FakeChatModel(structured_fail=True))
        assert "yang" not in service.get_keyword_from_query("hak yang dimiliki konsumen")

    def test_duplicates_are_removed(self):
        service = LLMService(model=FakeChatModel(keywords=["hak", "Hak", "hak"]))
        assert service.get_keyword_from_query("q") == ["hak"]

    def test_capped_at_five(self):
        service = LLMService(model=FakeChatModel(keywords=[f"k{i}" for i in range(20)]))
        assert len(service.get_keyword_from_query("q")) == 5

    def test_empty_query(self, llm_service):
        assert llm_service.get_keyword_from_query("  ") == []


class TestGeneration:
    def test_returns_the_model_answer(self, llm_service):
        assert llm_service.generate_answer_with_context("q", "konteks") == "Jawaban uji."

    def test_the_system_prompt_forbids_inventing_law(self, llm_service):
        llm_service.generate_answer_with_context("q", "konteks")
        prompt = llm_service.model.prompts[-1]

        assert "HANYA berdasarkan konteks" in prompt
        assert "Jangan mengarang" in prompt

    def test_empty_context_short_circuits_without_calling_the_model(self, llm_service):
        assert llm_service.generate_answer_with_context("q", "") == NO_ANSWER
        assert llm_service.model.prompts == []

    def test_a_model_failure_returns_a_message(self):
        service = LLMService(model=FakeChatModel(fail=True))
        assert service.generate_answer_with_context("q", "konteks") == GENERATION_FAILED

    def test_history_is_recorded(self, llm_service):
        llm_service.generate_answer_with_context("pertanyaan", "konteks")
        assert llm_service.chat_history[-1]["query"] == "pertanyaan"

    def test_history_is_included_in_later_prompts(self, llm_service):
        llm_service.generate_answer_with_context("pertama", "konteks")
        llm_service.generate_answer_with_context("kedua", "konteks")

        assert "pertama" in llm_service.model.prompts[-1]

    def test_history_is_bounded(self):
        service = LLMService(max_history_size=2, model=FakeChatModel())
        for i in range(5):
            service.generate_answer_with_context(f"q{i}", "konteks")

        assert len(service.chat_history) == 2

    def test_history_can_be_cleared(self, llm_service):
        llm_service.generate_answer_with_context("q", "konteks")
        llm_service.reset_history()
        assert not llm_service.chat_history

    def test_generate_from_results_formats_citations(self, llm_service):
        llm_service.generate_answer_from_results(
            "q", [RetrievalResult(document="teks", metadata={"title": "UU A"})]
        )
        assert "Sumber: UU A" in llm_service.model.prompts[-1]


class TestModelLifecycle:
    def test_construction_does_not_connect_or_pull(self):
        """Regression: __init__ shelled out to `ollama list` and, on a miss,
        blocked on a multi-gigabyte `ollama pull`."""
        assert LLMService()._model is None

    def test_auto_pull_is_off_by_default(self, monkeypatch):
        from core.config import get_settings

        get_settings.cache_clear()
        assert get_settings().LLM_AUTO_PULL is False

    def test_pull_is_skipped_when_auto_pull_is_disabled(self, monkeypatch):
        called = []
        monkeypatch.setattr(
            "subprocess.run", lambda *a, **k: called.append(a) or None
        )
        LLMService()._download_model_if_needed()
        assert not called
