// hooks/useVoiceAgent.js
import { useState, useRef, useCallback, useEffect } from "react";
import { askByVoice } from "../lib/api";

function encodeWAV(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);

  const writeString = (v, o, s) => {
    for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i));
  };
  const floatTo16BitPCM = (v, o, input) => {
    for (let i = 0; i < input.length; i++, o += 2) {
      const s = Math.max(-1, Math.min(1, input[i]));
      v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
    }
  };

  writeString(view, 0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeString(view, 8, "WAVE");
  writeString(view, 12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(view, 36, "data");
  view.setUint32(40, samples.length * 2, true);
  floatTo16BitPCM(view, 44, samples);

  return buffer;
}

export function useVoiceAgent() {
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [response, setResponse] = useState("");
  const [ttsAudioUrl, setTtsAudioUrl] = useState(null);
  const [sources, setSources] = useState([]);
  const [error, setError] = useState(null);

  const streamRef = useRef(null);
  const audioContextRef = useRef(null);
  const sourceRef = useRef(null);
  const processorRef = useRef(null);
  const pcmChunksRef = useRef([]);

  // Declared before its callers so their dependency arrays can name it.
  const cleanupAudioResources = useCallback(() => {
    // Disconnect and nullify processor
    if (processorRef.current) {
      try {
        processorRef.current.disconnect();
      } catch {
        // Ignore if already disconnected
      }
      processorRef.current = null;
    }

    // Disconnect and nullify source
    if (sourceRef.current) {
      try {
        sourceRef.current.disconnect();
      } catch {
        // Ignore if already disconnected
      }
      sourceRef.current = null;
    }

    // Stop and nullify media stream
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => {
        try {
          track.stop();
        } catch {
          // Ignore if already stopped
        }
      });
      streamRef.current = null;
    }

    // Clear PCM chunks
    pcmChunksRef.current = [];

    // Close AudioContext ONLY if it exists and is not already closed
    if (audioContextRef.current) {
      const ctx = audioContextRef.current;
      if (ctx.state !== "closed") {
        ctx.close().catch(err => {
          // Ignore errors if context is already closing/closed
          if (err.name !== "InvalidStateError") {
            console.warn("AudioContext close warning:", err);
          }
        });
      }
      audioContextRef.current = null;
    }
  }, []);

  const startRecording = useCallback(async () => {
    try {
      // Clean up any previous recording session first
      cleanupAudioResources();

      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, sampleRate: 16000, echoCancellation: true }
      });
      streamRef.current = stream;

      const audioContext = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 16000 });
      audioContextRef.current = audioContext;
      pcmChunksRef.current = [];

      const source = audioContext.createMediaStreamSource(stream);
      sourceRef.current = source;

      const processor = audioContext.createScriptProcessor(4096, 1, 1);
      processorRef.current = processor;

      processor.onaudioprocess = (e) => {
        const input = e.inputBuffer.getChannelData(0);
        pcmChunksRef.current.push(new Float32Array(input));
      };

      source.connect(processor);
      processor.connect(audioContext.destination);

      setIsRecording(true);
    } catch (err) {
      console.error("Failed to start recording:", err);
      cleanupAudioResources();
    }
  }, [cleanupAudioResources]);

  const stopRecording = useCallback(async () => {
    // If not recording or already processing, ignore
    if (!isRecording || isProcessing) return;

    setIsRecording(false);
    setIsProcessing(true);

    const audioContext = audioContextRef.current;
    const chunks = pcmChunksRef.current;

    if (!audioContext || chunks.length === 0) {
      console.warn("No audio data to process");
      setIsProcessing(false);
      cleanupAudioResources();
      return;
    }

    // Concatenate PCM chunks
    const totalLength = chunks.reduce((acc, c) => acc + c.length, 0);
    const samples = new Float32Array(totalLength);
    let offset = 0;
    for (const chunk of chunks) {
      samples.set(chunk, offset);
      offset += chunk.length;
    }

    // Encode to WAV
    const wavBuffer = encodeWAV(samples, audioContext.sampleRate);
    const wavBlob = new Blob([wavBuffer], { type: "audio/wav" });

    // Clean up audio nodes BEFORE sending request
    cleanupAudioResources();

    // Send to backend
    try {
      const data = await askByVoice(wavBlob);
      setTranscript(data.transcript || "");
      setResponse(data.response || "");
      setSources(data.sources || []);
      setError(null);
      setTtsAudioUrl(
        data.tts_audio_base64
          ? `data:audio/wav;base64,${data.tts_audio_base64}`
          : null,
      );
    } catch (err) {
      console.error("Voice processing error:", err);
      // Surface the failure instead of silently blanking the UI, which made a
      // backend error indistinguishable from the user saying nothing.
      setError(err instanceof Error ? err.message : "Gagal memproses suara.");
      setTranscript("");
      setResponse("");
      setSources([]);
      setTtsAudioUrl(null);
    } finally {
      setIsProcessing(false);
    }
  }, [isRecording, isProcessing, cleanupAudioResources]);

  const toggleRecording = useCallback(() => {
    if (isRecording || isProcessing) {
      stopRecording();
    } else {
      startRecording();
    }
  }, [isRecording, isProcessing, startRecording, stopRecording]);

  // Cleanup on component unmount
  useEffect(() => {
    return () => {
      cleanupAudioResources();
    };
  }, [cleanupAudioResources]);

  return {
    isRecording,
    isProcessing,
    transcript,
    response,
    sources,
    error,
    ttsAudioUrl,
    startRecording,
    stopRecording,
    toggleRecording
  };
}