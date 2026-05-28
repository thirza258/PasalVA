import React, { useState, useRef, useEffect, useCallback} from 'react';

// ─────────────────────────────────────────────────────────────
// 🔌 CUSTOM HOOKS (Logic & Side Effects)
// ─────────────────────────────────────────────────────────────

function useSpeechRecognition() {
  const [isListening, setIsListening] = useState(false);
  const [transcript, setTranscript] = useState('');
  const recognitionRef = useRef(null);

  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) return;

    const recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.lang = 'en-US';

    recognition.onresult = (e) => setTranscript(e.results[0][0].transcript);
    recognition.onend = () => setIsListening(false);
    recognition.onerror = () => setIsListening(false);

    recognitionRef.current = recognition;
  }, []);

  const toggleListening = useCallback(() => {
    if (!recognitionRef.current) {
      console.warn('Speech recognition not supported in this browser.');
      return;
    }
    if (isListening) recognitionRef.current.stop();
    else recognitionRef.current.start();
    setIsListening((prev) => !prev);
  }, [isListening]);

  return { isListening, transcript, toggleListening, setTranscript };
}

export default useSpeechRecognition;