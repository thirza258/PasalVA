"""Indonesian tokenization and sentence splitting."""

from __future__ import annotations

import pytest

from common.text import (
    INDONESIAN_STOPWORDS,
    split_sentences,
    tokenize,
    tokenize_for_bm25,
)


class TestTokenize:
    def test_hyphenated_compounds_survive(self):
        """Regression: the old regex stripped '-', turning the single most
        common word in an Indonesian legal corpus into 'undangundang'."""
        assert tokenize("Undang-Undang Dasar") == ["undang-undang", "dasar"]

    def test_reduplication_survives(self):
        assert "hak-hak" in tokenize("hak-hak asasi")

    def test_lowercased(self):
        assert tokenize("PASAL Lima") == ["pasal", "lima"]

    def test_digits_are_kept(self):
        assert tokenize("Nomor 8 Tahun 1999") == ["nomor", "8", "tahun", "1999"]

    def test_punctuation_is_dropped(self):
        assert tokenize("ayat (1), huruf a.") == ["ayat", "1", "huruf", "a"]

    def test_accented_characters_survive(self):
        """The old [^a-zA-Z0-9\\s] filter deleted every non-ASCII letter."""
        assert tokenize("café") == ["café"]

    def test_stopwords_are_removed_when_requested(self):
        tokens = tokenize("hak yang ada dalam undang-undang", stopwords=INDONESIAN_STOPWORDS)
        assert tokens == ["hak", "undang-undang"]

    @pytest.mark.parametrize("value", ["", None])
    def test_empty_input(self, value):
        assert tokenize(value) == []


class TestTokenizeForBM25:
    def test_compound_is_indexed_whole_and_split(self):
        tokens = tokenize_for_bm25("perundang-undangan")
        assert tokens == ["perundang-undangan", "perundang", "undangan"]

    def test_reduplication_is_not_split_into_duplicates(self):
        assert tokenize_for_bm25("hak-hak") == ["hak-hak"]

    def test_plain_words_are_untouched(self):
        assert tokenize_for_bm25("konsumen") == ["konsumen"]


class TestSplitSentences:
    def test_basic_split(self):
        assert split_sentences("Satu. Dua.") == ["Satu.", "Dua."]

    def test_legal_abbreviation_is_not_a_boundary(self):
        text = "Diatur dalam UU No. 8 Tahun 1999 tentang konsumen. Pasal lain berbeda."
        assert split_sentences(text) == [
            "Diatur dalam UU No. 8 Tahun 1999 tentang konsumen.",
            "Pasal lain berbeda.",
        ]

    def test_single_letter_initial_is_not_a_boundary(self):
        assert len(split_sentences("Ditulis oleh A. Budi Santoso.")) == 1

    def test_question_and_exclamation_split(self):
        assert len(split_sentences("Apa itu? Ini dia! Selesai.")) == 3

    def test_whitespace_is_normalised(self):
        assert split_sentences("  Satu   kalimat  saja.  ") == ["Satu kalimat saja."]

    @pytest.mark.parametrize("value", ["", None, "   "])
    def test_empty_input(self, value):
        assert split_sentences(value) == []

    def test_no_nltk_data_required(self):
        """Regression: nltk sent_tokenize raises LookupError without punkt."""
        assert split_sentences("Tidak butuh punkt. Sama sekali.") == [
            "Tidak butuh punkt.",
            "Sama sekali.",
        ]
