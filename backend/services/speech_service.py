import io
import logging
import typing

import torch
from transformers import (
    SpeechT5Processor, SpeechT5ForTextToSpeech, SpeechT5HifiGan, 
    AutoProcessor,  AutoModel, VitsModel, AutoTokenizer,
    WhisperProcessor, WhisperForConditionalGeneration, WhisperFeatureExtractor
)
import numpy as np
import scipy.io.wavfile
import torchaudio 
import asyncio
from  backend.core.config import get_settings
from datetime import datetime
import noisereduce as nr
import matplotlib.pyplot as plt
import requests
import os
import librosa
import librosa.display
import re

settings = get_settings()

class LocalMediaService:
    def __init__(self):
        self.logger = logging.getLogger("LocalMediaService")
        self.tts_model_id = settings.TTS_MODEL
        self.stt_model_id = settings.STT_MODEL

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        
        self.tts_model = VitsModel.from_pretrained(self.tts_model_id).to(self.device)
        self.tts_tokenizer = AutoTokenizer.from_pretrained(self.tts_model_id)
        
        self.tts_sampling_rate = self.tts_model.config.sampling_rate
        
        self.processor = WhisperProcessor.from_pretrained(self.stt_model_id)
        self.stt_model = WhisperForConditionalGeneration.from_pretrained(
            self.stt_model_id,
            torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32
        ).to(self.device)
        self.stt_model.config.forced_decoder_ids = None
        
    
    async def generate_speech_facebook(self, text: str) -> typing.AsyncIterator[bytes]:
        """
        Generates speech using the loaded Hugging Face VITS model and streams it as WAV bytes.
        """
        try:            
            if not text or not text.strip():
                self.logger.warning("[TTS] Received empty or whitespace-only text. No audio generated.")
                return
        
            if not isinstance(text, str) or not text.strip() or not re.search(r'[a-zA-Z0-9]', text):
                self.logger.warning("[TTS] Received empty, non-string, or non-alphanumeric text. No audio generated.")
                return
            
            self.logger.info(f"[TTS] Generating audio for: '{text}'")
            
            cleaned_text = self._clean_text(text)
            
            self.logger.info(f"[TTS] Cleaned text: '{cleaned_text[:50]}...'")  # Log cleaned text
            inputs = self.tts_tokenizer(cleaned_text, return_tensors="pt", padding=True).to(self.device)
            with torch.no_grad():
                output = self.tts_model(**inputs).waveform
            
            audio_data = output.cpu().to(torch.float32).numpy().squeeze()

            wav_buffer = io.BytesIO()
            int_audio = np.int16(audio_data * 32767)
            scipy.io.wavfile.write(wav_buffer, rate=self.tts_sampling_rate, data=int_audio)
            wav_buffer.seek(0)
            self.logger.info(f"[TTS] WAV buffer size: {len(wav_buffer.getvalue())} bytes")

            while True:
                chunk = wav_buffer.read(4096)
                if not chunk:
                    break
                yield chunk
                await asyncio.sleep(0.01)

            self.logger.info("[TTS] Streaming complete.")

        except Exception as e:
            self.logger.error(f"[TTS] CRITICAL ERROR during speech generation for text '{text[:50]}...': {e}", exc_info=True)
            
    async def transcribe_speech(self, audio_stream: typing.AsyncIterator[bytes]) -> str:
        """Transcribes speech using local Whisper model from raw PCM audio."""
        try:
            BROWSER_SAMPLING_RATE = 48000

            audio_bytes = b"".join([chunk async for chunk in audio_stream])
            if not audio_bytes:
                self.logger.info("Received empty audio stream.")
                return ""

            raw_waveform_np = np.frombuffer(audio_bytes, dtype=np.float32)

            raw_waveform_tensor = torch.from_numpy(raw_waveform_np).float().unsqueeze(0)

            if BROWSER_SAMPLING_RATE != self.stt_sampling_rate:
                resampler = torchaudio.transforms.Resample(
                    orig_freq=BROWSER_SAMPLING_RATE, new_freq=self.stt_sampling_rate
                )
                resampled_waveform_tensor = resampler(raw_waveform_tensor)
            else:
                resampled_waveform_tensor = raw_waveform_tensor
            
            resampled_waveform_np = resampled_waveform_tensor.squeeze().numpy()
            
            reduced_noise_audio = nr.reduce_noise(
                y=resampled_waveform_np,
                sr=self.stt_sampling_rate,  
                prop_decrease=0.5,
                stationary=True
            )
            
            # Save audio before and after noise reduction
            input_features = self.feature_extractor(
                reduced_noise_audio, 
                sampling_rate=self.stt_sampling_rate,
                return_tensors="pt"
            ).input_features.to(self.device)

            input_features = input_features.to(self.stt_model.dtype)
            
            forced_decoder_ids = self.stt_processor.get_decoder_prompt_ids(language="id", task="transcribe")

            with torch.no_grad():
                predicted_ids = self.stt_model.generate(input_features, forced_decoder_ids=forced_decoder_ids)
            
            transcription = self.stt_processor.batch_decode(predicted_ids, skip_special_tokens=True)[0]
            
            self.logger.info(f"Transcription result: '{transcription.strip()}'")
            return transcription.strip()
            
        except Exception as e:
            self.logger.error(f"Error in local STT transcription: {e}", exc_info=True)
            raise