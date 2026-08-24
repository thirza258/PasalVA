import {memo} from "react";

const ChatInput = memo(({ value, onChange, onSend, onKeyDown, isRecording, onToggleMic, isLoading, placeholder }) => (
  <footer className="bg-amber-100 border-t border-amber-300 p-4 relative z-20">
    <div className="flex items-center gap-3">
      <button
        onClick={onToggleMic}
        className={`p-3 rounded-full transition-all shadow-sm ${
          isRecording ? 'bg-red-500 text-white ring-4 ring-red-200 animate-pulse' : 'bg-amber-200 text-amber-800 hover:bg-amber-300 hover:shadow-md'
        }`}
        aria-label={isRecording ? 'Stop recording' : 'Start recording'}
        aria-pressed={isRecording}
      >
        🎤
      </button>
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder={placeholder || "Ketik pertanyaan Anda..."}
        className="flex-1 bg-amber-50/80 border border-amber-300 rounded-lg px-4 py-3 text-stone-800 text-lg focus:outline-none focus:ring-2 focus:ring-amber-400 focus:border-amber-400 placeholder:text-stone-400 backdrop-blur-sm"
        aria-label="Message input"
      />
      <button
        onClick={onSend}
        disabled={!value.trim() || isLoading}
        className="px-6 py-3 bg-amber-800 text-amber-50 font-bold text-lg rounded-lg hover:bg-amber-900 disabled:opacity-40 disabled:cursor-not-allowed transition shadow-md active:scale-95"
        aria-label="Send message"
      >
        Send
      </button>
    </div>
    {isRecording && (
      <p className="text-center text-xs text-red-600 mt-2 font-mono animate-pulse" aria-live="assertive">
        🔴 Mendengarkan... Silakan bicara
      </p>
    )}
  </footer>
));

export default ChatInput;