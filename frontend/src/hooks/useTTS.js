import { useState, useRef, useEffect, useCallback } from "react";

function useTTS(ttsEndpoint = '/api/tts') {
  const [isSpeaking, setIsSpeaking] = useState(false);
  const audioRef = useRef(null);

  const speak = useCallback(async (text) => {
    if (!text || !ttsEndpoint) return;
    stop(); // Stop any currently playing audio

    try {
      setIsSpeaking(true);

      // 🔧 ADAPT THIS TO YOUR TTS API FORMAT
      const response = await fetch(ttsEndpoint, {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
          // 'Authorization': 'Bearer YOUR_API_KEY' // Uncomment if needed
        },
        body: JSON.stringify({ text }) // Change to { input: text } or query params if your API expects it
      });

      if (!response.ok) throw new Error(`TTS request failed: ${response.status}`);

      // 🔹 HANDLE RESPONSE: Blob (standard audio file) or JSON/Base64
      const audioBlob = await response.blob();
      const audioUrl = URL.createObjectURL(audioBlob);

      const audio = new Audio(audioUrl);
      audioRef.current = audio;

      audio.onended = () => {
        setIsSpeaking(false);
        URL.revokeObjectURL(audioUrl); // Prevent memory leaks
      };
      audio.onerror = () => {
        setIsSpeaking(false);
        URL.revokeObjectURL(audioUrl);
      };

      await audio.play();
    } catch (err) {
      console.error('🔊 TTS Error:', err);
      setIsSpeaking(false);
    }
  }, [ttsEndpoint]);

  const stop = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
      setIsSpeaking(false);
    }
  }, []);

  useEffect(() => stop, [stop]); // Cleanup on unmount

  return { isSpeaking, speak, stop };
}

export default useTTS;