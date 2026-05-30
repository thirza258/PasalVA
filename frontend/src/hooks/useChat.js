// hooks/useChat.js
import { useState, useCallback } from "react";

// Generate unique ID: timestamp + random suffix to avoid collisions
const generateUniqueId = (role) => {
  const timestamp = Date.now();
  const random = Math.random().toString(36).slice(2, 8);
  return `${timestamp}-${role}-${random}`;
};

function useChat() {
  const [messages, setMessages] = useState([
    { 
      id: generateUniqueId("bot"), 
      role: "bot", 
      text: "Selamat datang di Pasal VA. Bagaimana saya bisa membantu Anda hari ini?" 
    }
  ]);
  const [isLoading, setIsLoading] = useState(false);

  // Add a message to the chat (user or bot)
  const addMessage = useCallback((text, options = {}) => {
    const { role = "user", id = null } = options;
    
    if (!text?.trim()) return null;
    
    const messageId = id || generateUniqueId(role);
    const newMsg = { 
      id: messageId, 
      role, 
      text: text.trim() 
    };
    
    setMessages((prev) => [...prev, newMsg]);
    return messageId;
  }, []);

  // Send a user message and optionally trigger backend request
  const sendMessage = useCallback(async (text, options = {}) => {
    const { role = "user", id = null, onBackendResponse = null } = options;
    
    // Add the user message immediately
    const messageId = addMessage(text, { role, id });
    if (!messageId) return null;
    
    // If this is a user message and a backend callback is provided, call it
    if (role === "user" && typeof onBackendResponse === "function") {
      setIsLoading(true);
      try {
        // Call the backend and add the response when it arrives
        const response = await onBackendResponse(text);
        if (response?.text) {
          addMessage(response.text, { role: "bot", id: response.id });
        }
      } catch (err) {
        console.error("Backend request failed:", err);
        addMessage("Sorry, I encountered an error processing your request.", { 
          role: "bot" 
        });
      } finally {
        setIsLoading(false);
      }
    }
    
    return messageId;
  }, [addMessage]);

  const clearMessages = useCallback(() => {
    setMessages([
      { 
        id: generateUniqueId("bot"), 
        role: "bot", 
        text: "Selamat datang di Pasal VA. Bagaimana saya bisa membantu Anda hari ini?" 
      }
    ]);
  }, []);

  return { 
    messages, 
    isLoading, 
    sendMessage, 
    addMessage,  // Exposed for direct bot message addition
    clearMessages 
  };
}

export default useChat;