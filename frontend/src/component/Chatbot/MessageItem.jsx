import { memo } from "react";

const MessageItem = memo(
  ({ msg, isLast, onSpeak, isSpeaking, isTTSProcessing }) => (
    <div className="group" aria-label={`${msg.role} message`}>
      <div className="flex items-start gap-3">
        <span
          className={`font-bold text-sm uppercase tracking-wider pt-1 ${
            msg.role === "user" ? "text-amber-700" : "text-emerald-700"
          }`}
        >
          {msg.role === "user" ? "Anda" : "Pasal Bot"}:
        </span>
        <div className="flex-1">
          <p className="text-stone-800 leading-relaxed text-lg whitespace-pre-wrap">
            {msg.text}
          </p>

          {/* Legal answers are only trustworthy with their sources visible. */}
          {msg.sources?.length > 0 && (
            <ul className="mt-2 space-y-1 text-sm text-stone-600">
              {msg.sources.map((source, i) => (
                <li key={source.frbr_uri || `${source.citation}-${i}`}>
                  <span className="font-semibold text-emerald-800">
                    [{i + 1}]
                  </span>{" "}
                  {source.citation}
                  {source.status && source.status !== "berlaku" && (
                    <span className="ml-2 px-1.5 py-0.5 rounded bg-red-100 text-red-700 text-xs font-medium">
                      {source.status}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>

        {msg.role === "bot" && (
          <button
            onClick={() => onSpeak(msg.text)}
            disabled={isSpeaking || isTTSProcessing}
            className="opacity-60 hover:opacity-100 p-2 rounded-full hover:bg-amber-200 transition disabled:opacity-30 disabled:cursor-not-allowed"
            aria-label="Dengarkan jawaban"
            title="Dengarkan jawaban"
          >
            {isTTSProcessing ? "⏳" : "🔊"}
          </button>
        )}
      </div>
      {!isLast && (
        <hr className="mt-4 mb-5 border-t-2 border-dashed border-amber-400/60" />
      )}
    </div>
  ),
);

export default MessageItem;
