import asyncio
import tempfile
import wave
import numpy as np
import gradio as gr
from services.speech_service import SpeechService  # adjust import
import soundfile as sf
service = SpeechService()

async def tts_async(text: str) -> str:
    # Collect all audio chunks
    audio_chunks = []
    async for chunk in service.generate_speech_facebook(text):
        audio_chunks.append(chunk)
    full_audio = b''.join(audio_chunks)

    # Save to a temporary WAV file (adjust format if needed)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        with wave.open(tmp.name, 'wb') as wav:
            # You may need to extract sample width, channels, etc. from your model
            # For VitsModel, typical: 1 channel, 16-bit, sample rate = service.tts_sampling_rate
            wav.setnchannels(1)
            wav.setsampwidth(2)  # 16-bit = 2 bytes
            wav.setframerate(service.tts_sampling_rate)
            wav.writeframes(full_audio)
        return tmp.name

# Synchronous Gradio entry point (runs the async function)
def text_to_speech(text: str):
    return asyncio.run(tts_async(text))

async def stt_async(audio_file_path: str) -> str:
    async def chunk_generator():
        with open(audio_file_path, "rb") as f:
            while chunk := f.read(4096):  # 4KB chunks
                yield chunk
    return await service.transcribe_speech(chunk_generator())

def speech_to_text(audio_file_path) -> str:
    if audio_file_path is None:
        return ""
    
    # Gradio tuple case: (sample_rate, np_array) → write to temp WAV
    if isinstance(audio_file_path, tuple):
        sr, audio_np = audio_file_path
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
            sf.write(tmp.name, audio_np, sr)
            audio_file_path = tmp.name

    return asyncio.run(stt_async(audio_file_path))

with gr.Blocks(title="Speech Service Demo") as demo:
    gr.Markdown("# Text-to-Speech & Speech-to-Text")
    with gr.Tab("TTS"):
        text_input = gr.Textbox(label="Enter text")
        audio_output = gr.Audio(label="Generated Speech")
        text_input.change(fn=text_to_speech, inputs=text_input, outputs=audio_output)
    with gr.Tab("STT"):
        mic_input = gr.Audio(sources=["microphone"], type="filepath", label="Speak here")
        text_output = gr.Textbox(label="Transcription")
        mic_input.change(fn=speech_to_text, inputs=mic_input, outputs=text_output)

if __name__ == "__main__":
    demo.launch(share=True)