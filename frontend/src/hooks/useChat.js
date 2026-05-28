import { useState, useCallback } from "react";

function useChat() {
  const [messages, setMessages] = useState([
    { id: Date.now().toString(), role: 'bot', text: 'Welcome to the archives. How may I assist you today?' }
  ]);
  const [isLoading, setIsLoading] = useState(false);

  const sendMessage = useCallback(async (text) => {
    if (!text.trim() || isLoading) return;
    const userMsg = { id: `${Date.now()}-user`, role: 'user', text: text.trim() };
    setMessages((prev) => [...prev, userMsg]);
    setIsLoading(true);

    // 🔹 REPLACE WITH REAL API CALL (fetch/axios)
    try {
      await new Promise((res) => setTimeout(res, 1000));
      const botMsg = {
        id: `${Date.now()}-bot`,
        role: 'bot',
        text: `I have received: "${userMsg.text}". This is a simulated response from Pasal Bot.`
      };
      setMessages((prev) => [...prev, botMsg]);
    } catch (err) {
      console.error('Failed to fetch response:', err);
      setMessages((prev) => [
        ...prev,
        { id: `${Date.now()}-err`, role: 'bot', text: '⚠️ Connection failed. Please try again.' }
      ]);
    } finally {
      setIsLoading(false);
    }
  }, [isLoading]);

  return { messages, isLoading, sendMessage };
}

export default useChat;