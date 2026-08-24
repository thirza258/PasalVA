import { useEffect, useRef, memo } from "react";
import MessageItem from "./MessageItem";

const MessageList = memo(({ messages, isLoading, onSpeak, isSpeaking, isTTSProcessing }) => {
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  return (
    <main className="flex-1 overflow-y-auto p-6 space-y-2 relative z-10" role="log" aria-live="polite">
      {messages.map((msg, i) => (
        <MessageItem
          key={msg.id}
          msg={msg}
          isLast={i === messages.length - 1}
          onSpeak={onSpeak}
          isSpeaking={isSpeaking}
          isTTSProcessing={isTTSProcessing}
        />
      ))}
      {isLoading && (
        <div className="flex items-start gap-3">
          <span className="font-bold text-sm uppercase tracking-wider pt-1 text-emerald-700">Pasal Bot:</span>
          <p className="text-stone-500 italic text-lg">Menyusun jawaban...</p>
        </div>
      )}
      <div ref={endRef} />
    </main>
  );
});

export default MessageList;
