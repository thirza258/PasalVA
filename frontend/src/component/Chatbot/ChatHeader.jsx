
export default function ChatHeader({ isSpeaking, isProcessing }) {
  return (
    <header className="bg-amber-100 border-b border-amber-300 p-4 flex items-center justify-between">
      <h1 className="text-xl font-bold text-stone-800">Pasal Voice Agent</h1>
      
      <div className="flex items-center gap-2">
        {isProcessing && (
          <span className="text-sm text-blue-600 animate-pulse">Thinking...</span>
        )}
        {isSpeaking && (
          <span className="text-sm text-green-600">🔊 Speaking</span>
        )}
      </div>
    </header>
  );
}