import { useEffect, useState } from "react";
import useChat from "../../hooks/useChat";
import useSpeechRecognition from "../../hooks/useSpeechRecognition";
import useSpeechSynthesis from "../../hooks/useSpeechSynthesis";
import BookFrame from "./BookFrame";
import ChatHeader from "./ChatHeader";
import MessageList from "./MessageList";
import ChatInput from "./ChatInput";

export default function PasalChatbot() {
  const { messages, isLoading, sendMessage } = useChat();
  const { isListening, transcript, toggleListening, setTranscript } = useSpeechRecognition();
  const { isSpeaking, speak } = useSpeechSynthesis();
  const [input, setInput] = useState('');

  // Sync voice transcript to input
  useEffect(() => {
    if (transcript) setInput(transcript);
  }, [transcript]);

  const handleSend = () => sendMessage(input);
  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="min-h-screen bg-stone-200 flex items-center justify-center p-4">
      <BookFrame>
        <ChatHeader isSpeaking={isSpeaking} />
        <MessageList messages={messages} isLoading={isLoading} onSpeak={speak} isSpeaking={isSpeaking} />
        <ChatInput
          value={input}
          onChange={setInput}
          onSend={handleSend}
          onKeyDown={handleKeyDown}
          isRecording={isListening}
          onToggleMic={toggleListening}
          isLoading={isLoading}
        />
      </BookFrame>
    </div>
  );
}