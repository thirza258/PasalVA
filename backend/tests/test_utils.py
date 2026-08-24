"""common.utils: the path/bytes confusion that broke /chat/voice."""

from __future__ import annotations

import wave
from pathlib import Path

from common.utils import stt_async, tts_async, tts_bytes_async


async def test_transcribes_raw_bytes(speech_service):
    assert await stt_async(b"RIFFaudio", service=speech_service) == speech_service.transcript
    assert speech_service.received_audio == [b"RIFFaudio"]


async def test_transcribes_a_file_path(tmp_path, speech_service):
    """Regression: the caller passed a temp-file PATH into a helper annotated
    `bytes`; the str was yielded into b"".join(), raising TypeError, so
    POST /chat/voice failed every time."""
    audio = tmp_path / "rec.wav"
    audio.write_bytes(b"RIFFfromfile")

    assert await stt_async(str(audio), service=speech_service) == speech_service.transcript
    assert speech_service.received_audio == [b"RIFFfromfile"]


async def test_accepts_a_pathlib_path(tmp_path, speech_service):
    audio = tmp_path / "rec.wav"
    audio.write_bytes(b"RIFFpath")
    assert await stt_async(audio, service=speech_service) == speech_service.transcript


async def test_empty_audio_short_circuits(speech_service):
    assert await stt_async(b"", service=speech_service) == ""


async def test_tts_bytes_are_returned_whole(speech_service):
    assert await tts_bytes_async("halo", service=speech_service) == speech_service.wav


async def test_tts_file_is_not_double_wrapped(tmp_path, speech_service, monkeypatch):
    """Regression: the helper fed an already-complete WAV (header included)
    through wave.writeframes, so the output's first 44 'audio' bytes were the
    original header."""
    monkeypatch.setattr(speech_service, "wav", _valid_wav())

    path = await tts_async("halo", service=speech_service)

    with wave.open(path, "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getframerate() == 16000
        assert handle.getnframes() == 100

    Path(path).unlink()


def _valid_wav() -> bytes:
    import io
    import struct

    frames = b"".join(struct.pack("<h", i) for i in range(100))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(frames)
    return buffer.getvalue()
