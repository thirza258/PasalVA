"""Standalone Gradio demo for the speech services.

Useful for checking STT/TTS in isolation, without the RAG pipeline or the React
frontend. Not part of the deployed application.

    python backend/gradio_wrapper.py
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import gradio as gr

from common.utils import stt_async, tts_async
from services.speech_service import SpeechService

service = SpeechService()


def text_to_speech(text: str):
    if not text or not text.strip():
        return None
    # tts_async writes the WAV bytes through verbatim. The previous version
    # re-wrapped an already-complete WAV in a second header via writeframes.
    return asyncio.run(tts_async(text, service=service))


def speech_to_text(audio) -> str:
    if audio is None:
        return ""

    # Gradio hands back either a path or a (sample_rate, ndarray) tuple.
    if isinstance(audio, tuple):
        import soundfile as sf

        sample_rate, samples = audio
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
            sf.write(tmp.name, samples, sample_rate)
            audio = tmp.name

    return asyncio.run(stt_async(audio, service=service))


with gr.Blocks(title="PasalVA Speech Demo") as demo:
    gr.Markdown("# PasalVA — Speech Services")

    with gr.Tab("Text to Speech"):
        text_input = gr.Textbox(label="Teks", lines=3)
        speak_button = gr.Button("Ucapkan", variant="primary")
        audio_output = gr.Audio(label="Hasil")
        # Fires on submit rather than on every keystroke, which used to
        # re-synthesize the whole string on each character typed.
        speak_button.click(fn=text_to_speech, inputs=text_input, outputs=audio_output)

    with gr.Tab("Speech to Text"):
        mic_input = gr.Audio(sources=["microphone", "upload"], type="filepath", label="Rekam")
        transcribe_button = gr.Button("Transkripsi", variant="primary")
        text_output = gr.Textbox(label="Transkrip", lines=3)
        transcribe_button.click(fn=speech_to_text, inputs=mic_input, outputs=text_output)


if __name__ == "__main__":
    demo.launch()
