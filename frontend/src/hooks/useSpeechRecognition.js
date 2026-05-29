// hooks/useSpeechRecognition.js
import { useState, useRef, useCallback, useEffect } from "react";

// WAV header encoder: 16-bit PCM, mono, specified sample rate
function encodeWAV(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);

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

function writeString(view, offset, str) {
  for (let i = 0; i < str.length; i++) {
    view.setUint8(offset + i, str.charCodeAt(i));
  }
}

function floatTo16BitPCM(view, offset, input) {
  for (let i = 0; i < input.length; i++, offset += 2) {
    const s = Math.max(-1, Math.min(1, input[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
  }
}

export default function useSpeechRecognition() {
  const [isListening, setIsListening] = useState(false);
  const [transcript, setTranscript] = useState("");

  const wsRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const streamRef = useRef(null);
  const audioContextRef = useRef(null);
  const sourceRef = useRef(null);
  const processorRef = useRef(null);
  const pcmChunksRef = useRef([]);

  const cleanupResources = useCallback(() => {
    if (processorRef.current) {
      processorRef.current.disconnect();
      processorRef.current = null;
    }
    if (sourceRef.current) {
      sourceRef.current.disconnect();
      sourceRef.current = null;
    }
    if (audioContextRef.current?.state !== "closed") {
      audioContextRef.current?.close();
      audioContextRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    pcmChunksRef.current = [];
  }, []);

  const connectWebSocket = useCallback(() => {
    return new Promise((resolve, reject) => {
      try {
        const ws = new WebSocket("ws://localhost:8000/chat/ws/mic");
        ws.binaryType = "arraybuffer";

        ws.onopen = () => {
          console.log("WebSocket connected");
          wsRef.current = ws;
          resolve(ws);
        };
        ws.onerror = (err) => {
          console.error("WebSocket error:", err);
          reject(err);
        };
        ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data);
            if (data.type === "transcription" && typeof data.text === "string") {
              setTranscript(data.text.trim());
            }
            if (data.type === "rag_response") {
              console.log("RAG Response:", data);
            }
            if (data.error) {
              console.error("Backend error:", data.error);
            }
          } catch (e) {
            console.error("Failed to parse websocket message:", e);
          }
        };
        ws.onclose = () => {
          console.log("WebSocket closed");
          wsRef.current = null;
        };
      } catch (err) {
        console.error("Error creating WebSocket:", err);
        reject(err);
      }
    });
  }, []);

  const startRecording = useCallback(async () => {
    try {
      console.log("Starting recording...");
      const ws = await connectWebSocket();
      console.log("Sending audio_start");
      ws.send(JSON.stringify({ type: "audio_start" }));

      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: 16000,
          echoCancellation: true,
          noiseSuppression: true,
        },
      });
      streamRef.current = stream;

      // Try WAV-compatible MIME types
      const tryMimeTypes = ["audio/wav", "audio/pcm", "audio/webm;codecs=pcm"];
      let selectedMime = "";
      for (const mime of tryMimeTypes) {
        if (MediaRecorder.isTypeSupported(mime)) {
          selectedMime = mime;
          console.log(`Using MIME: ${mime}`);
          break;
        }
      }

      if (selectedMime && (selectedMime.includes("wav") || selectedMime.includes("pcm"))) {
        // Use MediaRecorder with WAV/PCM output
        const recorder = new MediaRecorder(stream, { mimeType: selectedMime });
        mediaRecorderRef.current = recorder;

        recorder.ondataavailable = (event) => {
          if (event.data?.size > 0 && ws?.readyState === WebSocket.OPEN) {
            console.log(`Sending WAV chunk: ${event.data.size} bytes`);
            ws.send(event.data);
          }
        };
        recorder.onerror = (event) => console.error("Recorder error:", event);
        recorder.start(250);
        console.log("MediaRecorder started with WAV/PCM");
      } else {
        // Fallback: Web Audio API + manual WAV encoding
        console.log("WAV/PCM MIME not supported, using Web Audio API fallback");

        const audioContext = new (window.AudioContext || window.webkitAudioContext)({
          sampleRate: 16000,
        });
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
        mediaRecorderRef.current = { _isPCMFallback: true };
        console.log("Web Audio API recording started");
      }

      setIsListening(true);
    } catch (err) {
      console.error("Failed to start recording:", err);
      cleanupResources();
      throw err;
    }
  }, [connectWebSocket]);

  const stopRecording = useCallback(() => {
    try {
      console.log("Stopping recording...");
      const recorder = mediaRecorderRef.current;
      const ws = wsRef.current;
      const stream = streamRef.current;

      if (recorder?._isPCMFallback && audioContextRef.current) {
        console.log("Encoding PCM to WAV...");
        const pcmChunks = pcmChunksRef.current;
        const audioContext = audioContextRef.current;

        const totalLength = pcmChunks.reduce((acc, chunk) => acc + chunk.length, 0);
        const samples = new Float32Array(totalLength);
        let offset = 0;
        for (const chunk of pcmChunks) {
          samples.set(chunk, offset);
          offset += chunk.length;
        }

        const wavBuffer = encodeWAV(samples, audioContext.sampleRate);

        if (ws?.readyState === WebSocket.OPEN) {
          console.log(`Sending final WAV: ${wavBuffer.byteLength} bytes`);
          ws.send(wavBuffer);
        }

        processorRef.current?.disconnect();
        sourceRef.current?.disconnect();
        audioContext.close();
        audioContextRef.current = null;
        processorRef.current = null;
        sourceRef.current = null;
      } else if (recorder && recorder.state !== "inactive") {
        recorder.stop();
      }

      if (stream) {
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      }

      if (ws?.readyState === WebSocket.OPEN) {
        console.log("Sending audio_end");
        ws.send(JSON.stringify({ type: "audio_end" }));
      }

      cleanupResources();
      setIsListening(false);
      console.log("Recording stopped");
    } catch (err) {
      console.error("Failed to stop recording:", err);
    }
  }, []);

  

  const toggleListening = useCallback(() => {
    if (isListening) {
      stopRecording();
    } else {
      startRecording();
    }
  }, [isListening, startRecording, stopRecording]);

  useEffect(() => {
    return () => {
      if (isListening) stopRecording();
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.close();
      }
      cleanupResources();
    };
  }, [isListening, stopRecording, cleanupResources]);

  return {
    isListening,
    transcript,
    toggleListening,
    setTranscript,
  };
}