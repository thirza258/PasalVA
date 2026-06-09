import { useState, useRef, useEffect, useCallback } from "react";

function useTTS(ttsEndpoint = '/api/tts') {
  const [isSpeaking, setIsSpeaking] = useState(false);
  const audioRef = useRef(null);

  const speak = useCallback(async (text) => {
    if (!text || !ttsEndpoint) return;
    stop();

    try {
      setIsSpeaking(true);

      const response = await fetch(ttsEndpoint, {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ text }) 
      });

      if (!response.ok) throw new Error(`TTS request failed: ${response.status}`);

      const audioBlob = await response.blob();
      const audioUrl = URL.createObjectURL(audioBlob);

      const audio = new Audio(audioUrl);
      audioRef.current = audio;

      audio.onended = () => {
        setIsSpeaking(false);
        URL.revokeObjectURL(audioUrl);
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

  useEffect(() => stop, [stop]); 

  return { isSpeaking, speak, stop };
}

export default useTTS;