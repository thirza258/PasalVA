from services.speech_service import SpeechService
import tempfile
import wave

service = SpeechService()


async def stt_async(audio_file_path: str) -> str:
    async def chunk_generator():
        with open(audio_file_path, "rb") as f:
            while chunk := f.read(4096):  # 4KB chunks
                yield chunk
    return await service.transcribe_speech(chunk_generator())

async def tts_async(text: str) -> str:
    audio_chunks = []
    async for chunk in service.generate_speech_facebook(text):
        audio_chunks.append(chunk)
    full_audio = b''.join(audio_chunks)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        with wave.open(tmp.name, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2) 
            wav.setframerate(service.tts_sampling_rate)
            wav.writeframes(full_audio)
        return tmp.name