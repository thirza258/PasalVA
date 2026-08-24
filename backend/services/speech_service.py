"""Local Whisper STT and MMS-TTS speech synthesis.

Fixes carried in this rewrite:

* ``self.SATUAN`` and ``self.SKALA`` were referenced by the number-to-words
  helpers but never defined anywhere in the class. Any TTS text containing a
  digit raised ``AttributeError``, which the caller swallowed and turned into
  silence. Indonesian legal answers are made of digits ("Pasal 27 ayat (3)"),
  so this fired on essentially every real answer.
* Audio longer than Whisper's 30-second window was silently truncated. Long
  input is now chunked and decoded piece by piece.
* Model loading happened in ``__init__``, so importing any module that touched
  this one downloaded Whisper and VITS.
"""

from __future__ import annotations

import asyncio
import io
import logging
import re
import typing
from typing import Any, AsyncIterator, List, Optional

from core.config import get_settings

logger = logging.getLogger(__name__)

# 0-11 are irregular in Indonesian; 12-19 are formed with "belas".
SATUAN: List[str] = [
    "nol", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh",
    "delapan", "sembilan", "sepuluh", "sebelas",
]
SKALA: List[str] = ["", "ribu", "juta", "miliar", "triliun", "kuadriliun"]

# Abbreviations worth speaking as words rather than spelling out letter by letter.
ABBREVIATION_WORDS = {
    "UU": "undang undang",
    "UUD": "undang undang dasar",
    "PP": "peraturan pemerintah",
    "PERPPU": "peraturan pemerintah pengganti undang undang",
    "PERPRES": "peraturan presiden",
    "PERMEN": "peraturan menteri",
    "PERDA": "peraturan daerah",
    "KUHP": "kitab undang undang hukum pidana",
    "KUHPerdata": "kitab undang undang hukum perdata",
    "MK": "mahkamah konstitusi",
    "MA": "mahkamah agung",
    "DPR": "dewan perwakilan rakyat",
    "HAM": "hak asasi manusia",
}


def terbilang(n: int) -> str:
    """Render an integer as Indonesian words.

    >>> terbilang(1500)
    'seribu lima ratus'
    >>> terbilang(27)
    'dua puluh tujuh'
    """
    if n == 0:
        return SATUAN[0]
    if n < 0:
        return "negatif " + terbilang(-n)
    if n >= 1000 ** len(SKALA):
        # Beyond the scale table, reading the digits is better than nothing.
        return " ".join(SATUAN[int(d)] for d in str(n))

    groups: List[str] = []
    scale_idx = 0
    while n > 0:
        chunk = n % 1000
        if chunk > 0:
            words = _below_thousand(chunk)
            if chunk == 1 and scale_idx == 1:
                groups.append("seribu")
            else:
                if scale_idx > 0:
                    words = f"{words} {SKALA[scale_idx]}"
                groups.append(words)
        n //= 1000
        scale_idx += 1

    return " ".join(reversed(groups)).strip()


def _below_thousand(n: int) -> str:
    if n == 0:
        return ""
    if n <= 11:
        return SATUAN[n]
    if n < 20:
        return f"{SATUAN[n - 10]} belas"
    if n < 100:
        tens = f"{SATUAN[n // 10]} puluh"
        rest = n % 10
        return f"{tens} {SATUAN[rest]}" if rest else tens
    hundreds = "seratus" if n // 100 == 1 else f"{SATUAN[n // 100]} ratus"
    rest = n % 100
    return f"{hundreds} {_below_thousand(rest)}" if rest else hundreds


class SpeechService:
    """Whisper (STT) + MMS-TTS (TTS). Models load on first use."""

    SATUAN = SATUAN
    SKALA = SKALA

    def __init__(self, eager: bool = False):
        settings = get_settings()
        self.settings = settings
        self.logger = logging.getLogger("SpeechService")
        self.tts_model_id = settings.TTS_MODEL
        self.stt_model_id = settings.STT_MODEL
        self.stt_sampling_rate = 16000
        self.language = settings.STT_LANGUAGE

        self._device: Optional[str] = None
        self._tts_model = None
        self._tts_tokenizer = None
        self._tts_sampling_rate: Optional[int] = None
        self._stt_model = None
        self._stt_processor = None
        self._feature_extractor = None

        if eager:
            self._load_tts()
            self._load_stt()

    # -- lazy model loading -------------------------------------------------

    @property
    def device(self) -> str:
        if self._device is None:
            import torch

            self._device = "cuda" if torch.cuda.is_available() else "cpu"
            self.logger.info("speech models will run on %s", self._device)
        return self._device

    def _load_tts(self) -> None:
        if self._tts_model is not None:
            return
        from transformers import AutoTokenizer, VitsModel

        self.logger.info("loading TTS model %s", self.tts_model_id)
        self._tts_model = VitsModel.from_pretrained(self.tts_model_id).to(self.device)
        self._tts_model.eval()
        self._tts_tokenizer = AutoTokenizer.from_pretrained(self.tts_model_id)
        self._tts_sampling_rate = int(self._tts_model.config.sampling_rate)

    def _load_stt(self) -> None:
        if self._stt_model is not None:
            return
        import torch
        from transformers import (
            WhisperFeatureExtractor,
            WhisperForConditionalGeneration,
            WhisperProcessor,
        )

        self.logger.info("loading STT model %s", self.stt_model_id)
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        self._stt_processor = WhisperProcessor.from_pretrained(self.stt_model_id)
        self._stt_model = WhisperForConditionalGeneration.from_pretrained(
            self.stt_model_id, dtype=dtype
        ).to(self.device)
        self._stt_model.eval()
        # forced_decoder_ids conflicts with passing language=/task= to generate().
        self._stt_model.generation_config.forced_decoder_ids = None
        self._feature_extractor = WhisperFeatureExtractor.from_pretrained(self.stt_model_id)

    @property
    def tts_sampling_rate(self) -> int:
        if self._tts_sampling_rate is None:
            self._load_tts()
        return int(self._tts_sampling_rate)

    # -- text normalisation -------------------------------------------------

    def _expand_abbreviations(self, text: str) -> str:
        if not text:
            return text

        def replace(match: "re.Match[str]") -> str:
            token = match.group(0)
            known = ABBREVIATION_WORDS.get(token) or ABBREVIATION_WORDS.get(token.upper())
            if known:
                return known
            # Unknown all-caps run: spell it out so TTS does not mangle it.
            return " ".join(token)

        return re.sub(r"\b[A-Z]{2,}(?:[a-z]+)?\b", replace, text)

    def konversi_angka_ke_kata(self, text: str) -> str:
        """Replace every integer in ``text`` with its Indonesian words."""
        if not text:
            return ""

        def replacer(match: "re.Match[str]") -> str:
            raw = match.group(0)
            try:
                return terbilang(int(raw))
            except (ValueError, OverflowError):
                return raw

        return re.sub(r"\b\d+\b", replacer, text)

    def _clean_text(self, text: str) -> str:
        if not text:
            return ""
        text = self._expand_abbreviations(text)
        text = self.konversi_angka_ke_kata(text)
        text = re.sub(r"[^\w\s]", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    # -- TTS ----------------------------------------------------------------

    def synthesize(self, text: str) -> "Any":
        """Return a float32 waveform in [-1, 1], or ``None`` for empty input."""
        import numpy as np
        import torch

        if not isinstance(text, str) or not text.strip():
            self.logger.warning("[TTS] empty text; nothing to synthesize")
            return None

        cleaned = self._clean_text(text)
        if not cleaned or not re.search(r"\w", cleaned):
            self.logger.warning("[TTS] text has no pronounceable content")
            return None

        # VITS degrades badly on very long inputs; synthesize sentence groups.
        chunks = self._chunk_for_tts(cleaned, self.settings.TTS_MAX_CHARS)
        self._load_tts()

        pieces = []
        for chunk in chunks:
            inputs = self._tts_tokenizer(chunk, return_tensors="pt").to(self.device)
            with torch.no_grad():
                waveform = self._tts_model(**inputs).waveform
            pieces.append(waveform.cpu().to(torch.float32).numpy().squeeze())

        audio = np.concatenate(pieces) if len(pieces) > 1 else pieces[0]
        peak = float(np.max(np.abs(audio))) if audio.size else 0.0
        if peak > 1.0:
            audio = audio / peak
        return audio

    @staticmethod
    def _chunk_for_tts(text: str, max_chars: int) -> List[str]:
        from common.text import split_sentences

        sentences = split_sentences(text) or [text]
        chunks: List[str] = []
        current = ""
        for sentence in sentences:
            if not current:
                current = sentence
            elif len(current) + 1 + len(sentence) <= max_chars:
                current = f"{current} {sentence}"
            else:
                chunks.append(current)
                current = sentence
        if current:
            chunks.append(current)

        # A single sentence can still exceed the budget; hard-split it.
        out: List[str] = []
        for chunk in chunks:
            while len(chunk) > max_chars:
                cut = chunk.rfind(" ", 0, max_chars) or max_chars
                out.append(chunk[:cut].strip())
                chunk = chunk[cut:].strip()
            if chunk:
                out.append(chunk)
        return out

    def synthesize_wav_bytes(self, text: str) -> bytes:
        """Complete WAV file (with header) for ``text``. Empty bytes if silent."""
        import numpy as np
        import scipy.io.wavfile

        audio = self.synthesize(text)
        if audio is None or getattr(audio, "size", 0) == 0:
            return b""

        buffer = io.BytesIO()
        pcm = np.int16(np.clip(audio, -1.0, 1.0) * 32767)
        scipy.io.wavfile.write(buffer, rate=self.tts_sampling_rate, data=pcm)
        return buffer.getvalue()

    async def generate_speech_facebook(self, text: str) -> AsyncIterator[bytes]:
        """Stream a complete WAV file in 4 KiB chunks."""
        try:
            wav = await asyncio.to_thread(self.synthesize_wav_bytes, text)
        except Exception as exc:
            self.logger.error("[TTS] synthesis failed: %s", exc, exc_info=True)
            return

        if not wav:
            return

        self.logger.info("[TTS] streaming %d bytes", len(wav))
        for offset in range(0, len(wav), 4096):
            yield wav[offset : offset + 4096]

    # -- STT ----------------------------------------------------------------

    def transcribe_bytes(self, audio_bytes: bytes) -> str:
        """Transcribe a complete audio file held in memory."""
        import soundfile as sf
        import torch

        if not audio_bytes:
            return ""

        waveform, sample_rate = sf.read(
            io.BytesIO(audio_bytes), dtype="float32", always_2d=False
        )
        if waveform.ndim == 2:
            waveform = waveform.mean(axis=1)
        if waveform.size == 0:
            return ""

        if sample_rate != self.stt_sampling_rate:
            import torchaudio

            resampler = torchaudio.transforms.Resample(
                orig_freq=sample_rate, new_freq=self.stt_sampling_rate
            )
            waveform = (
                resampler(torch.from_numpy(waveform).float().unsqueeze(0))
                .squeeze(0)
                .numpy()
            )

        waveform = self._denoise(waveform)
        self._load_stt()

        # Whisper sees 30 seconds at a time. Longer audio used to be truncated
        # to the first window with no warning.
        window = int(self.settings.STT_CHUNK_LENGTH_S * self.stt_sampling_rate)
        segments = [waveform] if waveform.shape[0] <= window else [
            waveform[i : i + window] for i in range(0, waveform.shape[0], window)
        ]
        if len(segments) > 1:
            self.logger.info("[STT] long audio split into %d segments", len(segments))

        parts: List[str] = []
        for segment in segments:
            if segment.shape[0] < self.stt_sampling_rate * 0.1:
                continue  # sub-100ms tail, nothing to hear
            parts.append(self._transcribe_window(segment))

        return " ".join(p for p in parts if p).strip()

    def _denoise(self, waveform: "Any") -> "Any":
        try:
            import noisereduce as nr

            return nr.reduce_noise(
                y=waveform,
                sr=self.stt_sampling_rate,
                prop_decrease=0.5,
                stationary=True,
            )
        except Exception as exc:
            # Denoising is an enhancement; never let it fail a transcription.
            self.logger.warning("[STT] noise reduction skipped: %s", exc)
            return waveform

    def _transcribe_window(self, waveform: "Any") -> str:
        import torch

        features = self._feature_extractor(
            waveform, sampling_rate=self.stt_sampling_rate, return_tensors="pt"
        ).input_features.to(self.device)
        features = features.to(self._stt_model.dtype)

        with torch.no_grad():
            predicted = self._stt_model.generate(
                features,
                language=self.language,
                task="transcribe",
            )

        return self._stt_processor.batch_decode(predicted, skip_special_tokens=True)[
            0
        ].strip()

    async def transcribe_speech(
        self, audio_stream: typing.AsyncIterator[bytes]
    ) -> str:
        """Transcribe from an async byte stream."""
        chunks = [chunk async for chunk in audio_stream]
        audio_bytes = b"".join(chunks)
        if not audio_bytes:
            self.logger.info("[STT] received empty audio stream")
            return ""
        return await asyncio.to_thread(self.transcribe_bytes, audio_bytes)
