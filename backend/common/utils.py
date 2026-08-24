"""Async helpers around :class:`SpeechService`.

``stt_async`` previously declared ``audio_bytes: bytes`` but the only caller
passed a *file path string*. The string was yielded into ``b"".join(...)``,
which raises ``TypeError`` — so ``POST /chat/voice`` failed 100% of the time.
Both a path and raw bytes are accepted now.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any, Optional, Union

AudioSource = Union[bytes, bytearray, str, "os.PathLike[str]"]


def _read_audio(source: AudioSource) -> bytes:
    if isinstance(source, (bytes, bytearray)):
        return bytes(source)
    return Path(os.fspath(source)).read_bytes()


def _service(service: Optional[Any] = None) -> Any:
    if service is not None:
        return service
    from core.deps import get_speech_service

    return get_speech_service()


async def stt_async(source: AudioSource, service: Optional[Any] = None) -> str:
    """Transcribe audio given as bytes or as a path to an audio file."""
    audio_bytes = _read_audio(source)
    if not audio_bytes:
        return ""

    async def single_chunk():
        yield audio_bytes

    return await _service(service).transcribe_speech(single_chunk())


async def tts_bytes_async(text: str, service: Optional[Any] = None) -> bytes:
    """Complete WAV bytes for ``text`` (empty when there is nothing to say)."""
    chunks = []
    async for chunk in _service(service).generate_speech_facebook(text):
        chunks.append(chunk)
    return b"".join(chunks)


async def tts_async(text: str, service: Optional[Any] = None) -> str:
    """Write TTS output to a temp WAV file and return its path.

    The old version re-wrapped an already-complete WAV file (header included)
    in a second ``wave`` header via ``writeframes``, producing a file whose
    first 44 bytes of "audio" were the original header. Bytes from
    ``generate_speech_facebook`` are already a valid WAV, so they are written
    through verbatim.
    """
    audio = await tts_bytes_async(text, service=service)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        tmp.write(audio)
        return tmp.name
