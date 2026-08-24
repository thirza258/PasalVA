"""Speech service text normalisation and audio plumbing.

Model loading is never triggered here: everything under test is either pure
text processing or is driven through injected fakes.
"""

from __future__ import annotations

import pytest

from services.speech_service import SpeechService, terbilang


class TestTerbilang:
    """Regression: SATUAN and SKALA were referenced but never defined, so any
    TTS text containing a digit raised AttributeError. Indonesian legal answers
    are full of digits ("Pasal 27 ayat (3)"), so this fired constantly and the
    swallowed exception turned into silence."""

    @pytest.mark.parametrize(
        "number,expected",
        [
            (0, "nol"),
            (1, "satu"),
            (11, "sebelas"),
            (12, "dua belas"),
            (19, "sembilan belas"),
            (20, "dua puluh"),
            (27, "dua puluh tujuh"),
            (100, "seratus"),
            (101, "seratus satu"),
            (999, "sembilan ratus sembilan puluh sembilan"),
            (1000, "seribu"),
            (1500, "seribu lima ratus"),
            (1945, "seribu sembilan ratus empat puluh lima"),
            (2000, "dua ribu"),
            (1_000_000, "satu juta"),
        ],
    )
    def test_known_values(self, number, expected):
        assert terbilang(number) == expected

    def test_negative_numbers(self):
        assert terbilang(-5) == "negatif lima"

    def test_billions(self):
        assert terbilang(45_000_000_000) == "empat puluh lima miliar"

    def test_absurdly_large_numbers_do_not_crash(self):
        assert terbilang(10**30)

    def test_no_attribute_error_on_the_class(self):
        assert SpeechService.SATUAN[1] == "satu"
        assert "ribu" in SpeechService.SKALA


class TestTextNormalisation:
    @pytest.fixture
    def service(self):
        return SpeechService()

    def test_a_legal_citation_is_fully_verbalised(self, service):
        """The exact shape that used to crash the whole TTS path."""
        cleaned = service._clean_text("Pasal 27 ayat 3 UU 11 Tahun 2008")

        assert "dua puluh tujuh" in cleaned
        assert "undang undang" in cleaned
        assert "dua ribu delapan" in cleaned

    def test_known_abbreviations_become_words(self, service):
        assert "kitab undang undang hukum pidana" in service._clean_text("KUHP")

    def test_unknown_abbreviations_are_spelled_out(self, service):
        assert "X Y Z" in service._expand_abbreviations("XYZ")

    def test_punctuation_is_removed(self, service):
        assert "," not in service._clean_text("satu, dua, tiga")

    def test_whitespace_is_collapsed(self, service):
        assert service._clean_text("a    b") == "a b"

    @pytest.mark.parametrize("value", ["", None])
    def test_empty_input(self, service, value):
        assert service._clean_text(value) == ""

    def test_numbers_inside_words_are_left_alone(self, service):
        assert "covid19" in service._clean_text("covid19").lower()


class TestTTSChunking:
    def test_short_text_is_one_chunk(self):
        assert SpeechService._chunk_for_tts("Kalimat pendek.", 600) == ["Kalimat pendek."]

    def test_long_text_is_split_on_sentence_boundaries(self):
        text = " ".join(f"Ini kalimat nomor {i} yang cukup panjang." for i in range(40))
        chunks = SpeechService._chunk_for_tts(text, 200)

        assert len(chunks) > 1
        assert all(len(c) <= 200 for c in chunks)

    def test_an_oversized_single_sentence_is_hard_split(self):
        chunks = SpeechService._chunk_for_tts("kata " * 200, 100)
        assert all(len(c) <= 100 for c in chunks)

    def test_nothing_is_lost(self):
        text = "Satu dua tiga. Empat lima enam. Tujuh delapan sembilan."
        joined = " ".join(SpeechService._chunk_for_tts(text, 25))
        assert set(text.split()) == set(joined.split())


class TestLazyLoading:
    def test_construction_loads_no_models(self):
        """Regression: __init__ downloaded Whisper and VITS, so importing any
        module that touched this one pulled gigabytes."""
        service = SpeechService()

        assert service._tts_model is None
        assert service._stt_model is None
        assert service._device is None


class TestAsyncPlumbing:
    async def test_streaming_yields_the_complete_wav(self, monkeypatch):
        service = SpeechService()
        monkeypatch.setattr(service, "synthesize_wav_bytes", lambda text: b"RIFF" + b"x" * 9000)

        chunks = [c async for c in service.generate_speech_facebook("halo")]

        assert b"".join(chunks) == b"RIFF" + b"x" * 9000
        assert len(chunks) > 1

    async def test_empty_synthesis_yields_nothing(self, monkeypatch):
        service = SpeechService()
        monkeypatch.setattr(service, "synthesize_wav_bytes", lambda text: b"")

        assert [c async for c in service.generate_speech_facebook("")] == []

    async def test_a_synthesis_failure_yields_nothing_rather_than_raising(self, monkeypatch):
        service = SpeechService()
        monkeypatch.setattr(
            service,
            "synthesize_wav_bytes",
            lambda text: (_ for _ in ()).throw(RuntimeError("model missing")),
        )
        assert [c async for c in service.generate_speech_facebook("halo")] == []

    async def test_empty_stream_transcribes_to_empty_string(self):
        service = SpeechService()

        async def empty():
            return
            yield  # pragma: no cover

        assert await service.transcribe_speech(empty()) == ""
