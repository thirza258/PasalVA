import { useState, useCallback, useRef } from "react";



function useSpeechSynthesis(){
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [isTTSProcessing, setIsTTSProcessing] = useState(false);
  const [error, setError] = useState(null);
  const audioRef = useRef(null);
  const blobUrlRef = useRef(null);

  const cleanup = useCallback(() => {
    if (blobUrlRef.current) {
      URL.revokeObjectURL(blobUrlRef.current);
      blobUrlRef.current = null;
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    setIsSpeaking(false);
  }, []);

  const stop = useCallback(() => {
    cleanup();
  }, [cleanup]);

  const speak = useCallback(async (text) => {
    if (!text) return;
    
    // Cancel any ongoing playback
    cleanup();
    setError(null);
    setIsTTSProcessing(true);

    try {
      // Send text to backend TTS endpoint
      // Note: Adjust body format based on your FastAPI signature
      const response = await fetch("http://localhost:8000/chat/tts", {
        method: "POST",
        headers: {
          "Content-Type": "application/json", // or "application/x-www-form-urlencoded"
        },
        body: JSON.stringify({ text }), // If your API expects JSON body
        // Alternative for form-data (if your API expects text as form field):
        // body: new URLSearchParams({ text }),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.detail || `TTS request failed: ${response.status}`);
      }

      // Convert response to blob and create object URL
      const audioBlob = await response.blob();
      const blobUrl = URL.createObjectURL(audioBlob);
      blobUrlRef.current = blobUrl;

      // Create and configure audio element
      const audio = new Audio(blobUrl);
      audioRef.current = audio;

      audio.onplay = () => {
        setIsTTSProcessing(false);
        setIsSpeaking(true);
      };
      audio.onended = cleanup;
      audio.onerror = (e) => {
        console.error("Audio playback error:", e);
        setError("Failed to play audio");
        cleanup();
      };

      // Start playback
      await audio.play();
    } catch (err) {
      console.error("TTS error:", err);
      setError(err instanceof Error ? err.message : "Unknown error");
      setIsTTSProcessing(false);
    }
  }, [cleanup]);

  return { isSpeaking, isTTSProcessing, speak, stop, error };
}

export default useSpeechSynthesis;