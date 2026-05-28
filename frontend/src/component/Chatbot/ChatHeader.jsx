import {memo} from "react";

const ChatHeader = memo(({ isSpeaking }) => (
  <header className="bg-amber-100 border-b border-amber-300 p-4 flex justify-between items-center shadow-sm relative z-20">
    <h1 className="text-2xl font-bold text-amber-900 tracking-wide">📖 Pasal Bot</h1>
    <span
      className={`text-xs px-2 py-1 rounded-full font-mono ${
        isSpeaking ? 'bg-emerald-200 text-emerald-800 animate-pulse' : 'bg-amber-200 text-amber-800'
      }`}
      aria-live="polite"
    >
      {isSpeaking ? '🔊 Speaking...' : 'Voice Ready'}
    </span>
  </header>
));

export default ChatHeader;