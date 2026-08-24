// hooks/useChat.js
import { useCallback, useRef, useState } from "react";
import { askQuestion } from "../lib/api";

const WELCOME =
  "Selamat datang di Pasal VA. Bagaimana saya bisa membantu Anda hari ini?";

const generateUniqueId = (role) =>
  `${Date.now()}-${role}-${Math.random().toString(36).slice(2, 8)}`;

const welcomeMessage = () => ({
  id: generateUniqueId("bot"),
  role: "bot",
  text: WELCOME,
});

function useChat() {
  const [messages, setMessages] = useState([welcomeMessage()]);
  const [isLoading, setIsLoading] = useState(false);
  const inFlightRef = useRef(null);

  const addMessage = useCallback((text, options = {}) => {
    const { role = "user", id = null, sources = null } = options;
    if (!text?.trim()) return null;

    const messageId = id || generateUniqueId(role);
    setMessages((prev) => [
      ...prev,
      { id: messageId, role, text: text.trim(), sources },
    ]);
    return messageId;
  }, []);

  // Ask the backend and append its answer.
  //
  // The previous version only sent a request when the caller passed an
  // `onBackendResponse` callback — and the one place that mattered, the Send
  // button, never did. Typing a question echoed it into the transcript and did
  // nothing else: the backend was never contacted at all.
  const sendMessage = useCallback(
    async (text, options = {}) => {
      const { role = "user", id = null, ask = null, sources = null } = options;

      const messageId = addMessage(text, { role, id, sources });
      if (!messageId) return null;

      const shouldAsk = ask ?? role === "user";
      if (!shouldAsk) return messageId;

      // A second question supersedes the first rather than racing it.
      inFlightRef.current?.abort();
      const controller = new AbortController();
      inFlightRef.current = controller;

      setIsLoading(true);
      try {
        const result = await askQuestion(text.trim(), {
          signal: controller.signal,
        });
        addMessage(result.answer, { role: "bot", sources: result.sources });
      } catch (err) {
        if (err.name === "AbortError") return messageId;
        console.error("Backend request failed:", err);
        addMessage(
          "Maaf, terjadi kesalahan saat memproses pertanyaan Anda. Silakan coba lagi.",
          { role: "bot" },
        );
      } finally {
        if (inFlightRef.current === controller) {
          inFlightRef.current = null;
          setIsLoading(false);
        }
      }

      return messageId;
    },
    [addMessage],
  );

  const clearMessages = useCallback(() => {
    inFlightRef.current?.abort();
    setMessages([welcomeMessage()]);
  }, []);

  return { messages, isLoading, sendMessage, addMessage, clearMessages };
}

export default useChat;
