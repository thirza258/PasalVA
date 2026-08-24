import { useCallback, useEffect, useRef, useState } from "react";
import { synthesizeSpeech } from "../lib/api";

function useSpeechSynthesis() {
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [isTTSProcessing, setIsTTSProcessing] = useState(false);
  const [error, setError] = useState(null);
  const audioRef = useRef(null);
  const blobUrlRef = useRef(null);
  const abortRef = useRef(null);

  const cleanup = useCallback(() => {
    // An in-flight TTS request also has to be cancelled, or a slow response
    // arrives after the user has moved on and starts playing over them.
    abortRef.current?.abort();
    abortRef.current = null;

    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (blobUrlRef.current) {
      URL.revokeObjectURL(blobUrlRef.current);
      blobUrlRef.current = null;
    }
    setIsSpeaking(false);
    setIsTTSProcessing(false);
  }, []);

  const stop = useCallback(() => cleanup(), [cleanup]);

  const speak = useCallback(
    async (text) => {
      if (!text?.trim()) return;

      cleanup();
      setError(null);
      setIsTTSProcessing(true);

      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const audioBlob = await synthesizeSpeech(text, {
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;

        const blobUrl = URL.createObjectURL(audioBlob);
        blobUrlRef.current = blobUrl;

        const audio = new Audio(blobUrl);
        audioRef.current = audio;

        audio.onplay = () => {
          setIsTTSProcessing(false);
          setIsSpeaking(true);
        };
        audio.onended = cleanup;
        audio.onerror = () => {
          setError("Gagal memutar audio.");
          cleanup();
        };

        await audio.play();
      } catch (err) {
        if (err.name === "AbortError") return;
        console.error("TTS error:", err);
        setError(err instanceof Error ? err.message : "Terjadi kesalahan TTS.");
        setIsTTSProcessing(false);
      }
    },
    [cleanup],
  );

  useEffect(() => cleanup, [cleanup]);

  return { isSpeaking, isTTSProcessing, speak, stop, error };
}

export default useSpeechSynthesis;
