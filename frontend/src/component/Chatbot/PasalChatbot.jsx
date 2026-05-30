// components/PasalChatbot.jsx
import { useEffect, useState, useCallback, useRef } from "react";
import useChat from "../../hooks/useChat";
import { useVoiceAgent } from "../../hooks/useVoiceAgent";
import useSpeechSynthesis from "../../hooks/useSpeechSynthesis";
import BookFrame from "./BookFrame";
import ChatHeader from "./ChatHeader";
import MessageList from "./MessageList";
import ChatInput from "./ChatInput";

export default function PasalChatbot() {
  const { messages, isLoading, sendMessage } = useChat();
  const {
    isRecording,
    isProcessing,
    transcript,
    response,
    ttsAudioUrl,
    startRecording,
    stopRecording,
  } = useVoiceAgent();
  const { isSpeaking, isTTSProcessing, speak, stop, error } = useSpeechSynthesis();

  const [input, setInput] = useState("");
  const isUserTypingRef = useRef(false);
  const isAnyLoading = isLoading || isTTSProcessing || isProcessing;

  // Send voice response to chat when available
  useEffect(() => {
    const responseStr = typeof response === "string" ? response : "";
    const transcriptStr = typeof transcript === "string" ? transcript : "";

    if (!responseStr || !transcriptStr) return;

    // Check if messages with this exact text already exist (using 'text' field)
    const hasUserMessage = messages.some(
      (m) => m.role === "user" && m.text === transcriptStr,
    );
    const hasAssistantMessage = messages.some(
      (m) => m.role === "bot" && m.text === responseStr,
    );

    // Only add if they don't exist
    if (!hasUserMessage && transcriptStr.trim()) {
      sendMessage(transcriptStr);
    }

    if (!hasAssistantMessage && responseStr.trim()) {
      // Add slight delay for ordering, with unique ID generation handled by useChat
      setTimeout(() => {
        sendMessage(responseStr, { role: "bot" });
      }, 50);
    }
  }, [response, transcript, messages, sendMessage]);

  // Auto-speak TTS response when available
  useEffect(() => {
    const responseStr = typeof response === "string" ? response : "";

    if (ttsAudioUrl && responseStr) {
      const audio = new Audio(ttsAudioUrl);
      audio.play().catch((err) => console.error("TTS playback failed:", err));
    }
  }, [ttsAudioUrl, response]);

    useEffect(() => {
    return () => {
      stop(); // Clean up audio resources
    };
  }, [stop]);


  // Track manual typing to avoid conflicts
  const handleInputChange = useCallback((value) => {
    isUserTypingRef.current = value.length > 0;
    setInput(value);
  }, []);

  const handleSend = useCallback(() => {
    if (input.trim()) {
      sendMessage(input);
      setInput("");
      isUserTypingRef.current = false;
    }
  }, [input, sendMessage]);

  const handleKeyDown = useCallback(
    (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    },
    [handleSend],
  );

  // Toggle voice recording
  const handleToggleVoice = useCallback(() => {
    if (isRecording) {
      stopRecording();
    } else {
      startRecording();
    }
  }, [isRecording, startRecording, stopRecording]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (isRecording) stopRecording();
    };
  }, [isRecording, stopRecording]);

  // Determine loading state (text or voice processing)

  return (
    <div className="min-h-screen bg-stone-200 flex items-center justify-center p-4">
      <BookFrame>
        <ChatHeader 
          isSpeaking={isSpeaking}
          isProcessing={isProcessing}
        />
        
        <MessageList 
          messages={messages} 
          isLoading={isAnyLoading} 
          onSpeak={speak} 
          isSpeaking={isSpeaking}
        />
        
        <ChatInput
          value={input}
          onChange={handleInputChange}
          onSend={handleSend}
          onKeyDown={handleKeyDown}
          isRecording={isRecording}
          onToggleMic={handleToggleVoice}
          isLoading={isAnyLoading}
          placeholder={isRecording ? "Listening..." : isProcessing ? "Processing..." : "Type or speak..."}
        />

        {/* Voice status indicator */}
        {(isRecording || isProcessing) && (
          <div className="fixed bottom-24 left-1/2 -translate-x-1/2 px-4 py-2 rounded-full text-sm font-medium shadow-lg animate-pulse z-50"
               style={{ 
                 background: isRecording ? "#ef4444" : "#3b82f6",
                 color: "white"
               }}>
            {isRecording ? "Recording..." : "Processing..."}
          </div>
        )}

        {/* Error toast for TTS failures */}
        {error && (
          <div className="fixed bottom-24 left-1/2 -translate-x-1/2 px-4 py-2 rounded-full text-sm font-medium shadow-lg bg-red-500 text-white z-50 animate-pulse">
            {error}
          </div>
        )}
      </BookFrame>
    </div>
  );
}
