import io
import logging
import typing

import torch
from transformers import ( VitsModel, AutoTokenizer,
    WhisperProcessor, WhisperForConditionalGeneration, WhisperFeatureExtractor
)
import numpy as np
import scipy.io.wavfile
import torchaudio 
import asyncio
from  core.config import get_settings
from datetime import datetime
import noisereduce as nr
import matplotlib.pyplot as plt
import os
import re
import soundfile as sf

settings = get_settings()

class SpeechService:
    def __init__(self):
        self.logger = logging.getLogger("LocalMediaService")
        self.tts_model_id = settings.TTS_MODEL
        self.stt_model_id = settings.STT_MODEL

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        
        self.tts_model = VitsModel.from_pretrained(self.tts_model_id).to(self.device)
        self.tts_tokenizer = AutoTokenizer.from_pretrained(self.tts_model_id)
        
        self.tts_sampling_rate = self.tts_model.config.sampling_rate
        self.stt_sampling_rate = 16000
        
        self.stt_processor = WhisperProcessor.from_pretrained(self.stt_model_id)
        self.stt_model = WhisperForConditionalGeneration.from_pretrained(
            self.stt_model_id,
            torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32
        ).to(self.device)
        self.stt_model.generation_config.suppress_tokens = []
        self.stt_model.generation_config.begin_suppress_tokens = []
        self.stt_model.generation_config.forced_decoder_ids = None
        self.feature_extractor = WhisperFeatureExtractor.from_pretrained(self.stt_model_id)
        
    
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
        """Transcribes speech using local Whisper model from an audio file stream."""
        try:
            audio_bytes = b"".join([chunk async for chunk in audio_stream])
            if not audio_bytes:
                self.logger.info("Received empty audio stream.")
                return ""

    
            audio_buffer = io.BytesIO(audio_bytes)
            raw_waveform_np, file_sample_rate = sf.read(audio_buffer, dtype="float32", always_2d=False)

            # If stereo, mix down to mono
            if raw_waveform_np.ndim == 2:
                raw_waveform_np = raw_waveform_np.mean(axis=1)

            raw_waveform_tensor = torch.from_numpy(raw_waveform_np).float().unsqueeze(0)

            # Resample only if needed
            if file_sample_rate != self.stt_sampling_rate:
                resampler = torchaudio.transforms.Resample(
                    orig_freq=file_sample_rate, new_freq=self.stt_sampling_rate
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

            input_features = self.feature_extractor(
                reduced_noise_audio,
                sampling_rate=self.stt_sampling_rate,
                return_tensors="pt"
            ).input_features.to(self.device)

            input_features = input_features.to(self.stt_model.dtype)

            with torch.no_grad():
                predicted_ids = self.stt_model.generate(
                    input_features,
                    attention_mask=torch.ones(input_features.shape[:2], dtype=torch.long, device=self.device),
                    language="id",
                    task="transcribe",
                )

            transcription = self.stt_processor.batch_decode(predicted_ids, skip_special_tokens=True)[0]

            self.logger.info(f"Transcription result: '{transcription.strip()}'")
            return transcription.strip()

        except Exception as e:
            self.logger.error(f"Error in local STT transcription: {e}", exc_info=True)
            raise
        
    def _expand_abbreviations(self, text: str) -> str:
        """
        Simple abbreviation expander for Indonesian TTS.
        
        """
        if not text:
            return text
        
        pattern = r'\b([A-Z]{2,})\b'
        
        def replace_abbrev(match):
            abbrev = match.group(1)

            return " ".join(abbrev)
        
        return re.sub(pattern, replace_abbrev, text)
    
    def _clean_text(self, text: str) -> str:
        """
        Cleans and preprocesses text for TTS:
        1. Expand abbreviations → 2. Convert numbers → 3. Clean punctuation
        """
        if not text:
            return ""
        
        text = self._expand_abbreviations(text)
        
        cleaned_text = self.konversi_angka_ke_kata(text)
        
        cleaned_text = re.sub(r"[^\w\s]", "", cleaned_text)
        cleaned_text = re.sub(r"\s+", " ", cleaned_text).strip()
    
        return cleaned_text
    
    def _terbilang_helper(self, n: int) -> str:
        """
        Fungsi pembantu rekursif untuk mengonversi angka di bawah 1000.
        Ini adalah inti dari logika konversi per tiga digit.
        """
        if n == 0:
            return ""
        
        if n <= 11:
            # Untuk angka 0-11
            return self.SATUAN[n]
        if n < 20:
            # Untuk angka 12-19 ("belasan")
            return self.SATUAN[n - 10] + " belas"
        if n < 100:
            # Untuk angka 20-99 ("puluhan")
            parts = []
            parts.append(self.SATUAN[n // 10] + " puluh")
            remainder = n % 10
            if remainder > 0:
                parts.append(self.SATUAN[remainder])
            return " ".join(parts)
        if n < 1000:
            # Untuk angka 100-999 ("ratusan")
            parts = []
            if n // 100 == 1:
                parts.append("seratus")
            else:
                parts.append(self.SATUAN[n // 100] + " ratus")
            remainder = n % 100
            if remainder > 0:
                parts.append(self._terbilang_helper(remainder))
            return " ".join(parts)
            
        return ""  # Seharusnya tidak pernah tercapai oleh helper ini

    def _konversi_nilai_ke_kata(self, n: int) -> str:
        """
        Mengonversi nilai integer menjadi representasi kata lengkap.
        Menangani skala besar seperti ribu, juta, dst.
        """
        if n == 0:
            return "nol"
        
        # Handle negative numbers
        if n < 0:
            return "negatif " + self._konversi_nilai_ke_kata(-n)
        
        # Batasi angka yang terlalu besar untuk mencegah masalah performa/overflow
        if n >= 1000 ** len(self.SKALA):
            return str(n)  # Kembalikan sebagai angka jika terlalu besar

        list_kata = []
        skala_idx = 0
        
        while n > 0:
            # Ambil 3 digit terakhir dari angka
            tiga_digit = n % 1000
            
            if tiga_digit > 0:
                # Konversi 3 digit ini menjadi kata-kata
                kata_tiga_digit = self._terbilang_helper(tiga_digit).strip()
                
                # Penanganan khusus untuk "seribu" (bukan "satu ribu")
                if kata_tiga_digit == 'satu' and skala_idx == 1:  # skala_idx 1 = ribu
                    list_kata.append('seribu')
                else:
                    # Tambahkan skala jika ada (misal: "juta", "ribu")
                    if skala_idx > 0:
                        kata_tiga_digit += " " + self.SKALA[skala_idx]
                    list_kata.append(kata_tiga_digit)
            
            # Pindah ke 3 digit berikutnya
            n //= 1000
            skala_idx += 1
            
        # Balik urutan list (karena kita memproses dari skala terkecil) dan gabungkan
        return " ".join(reversed(list_kata)).strip()
    
    def konversi_angka_ke_kata(self, text: str) -> str:
        """
        Mencari semua angka dalam teks dan mengonversinya ke dalam format
        kata dalam Bahasa Indonesia (misal: "1500" menjadi "seribu lima ratus").
        """
        if not text:
            return ""

        def replacer(match):
            """Fungsi yang akan dipanggil untuk setiap angka yang ditemukan."""
            num_str = match.group(0)
            try:
                num = int(num_str)
                return self._konversi_nilai_ke_kata(num)
            except (ValueError, OverflowError):
                return num_str
            
        return re.sub(r'\b\d+\b', replacer, text)