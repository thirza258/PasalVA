
import {memo} from "react";

const MessageItem = memo(({ msg, isLast, onSpeak, isSpeaking }) => (
  <div className="group" aria-label={`${msg.role} message`}>
    <div className="flex items-start gap-3">
      <span className={`font-bold text-sm uppercase tracking-wider pt-1 ${msg.role === 'user' ? 'text-amber-700' : 'text-emerald-700'}`}>
        {msg.role === 'user' ? 'You' : 'Pasal Bot'}:
      </span>
      <p className="text-stone-800 leading-relaxed text-lg flex-1 whitespace-pre-wrap">{msg.text}</p>
      {msg.role === 'bot' && (
        <button
          onClick={() => onSpeak(msg.text)}
          disabled={isSpeaking}
          className="opacity-60 hover:opacity-100 p-2 rounded-full hover:bg-amber-200 transition disabled:opacity-30"
          aria-label="Listen to response"
          title="Listen to response"
        >
          🔊
        </button>
      )}
    </div>
    {!isLast && <hr className="mt-4 mb-5 border-t-2 border-dashed border-amber-400/60" />}
  </div>
));

export default MessageItem;