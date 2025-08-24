// components/Chat/ChatWindow.jsx
import React, { useRef, useEffect } from "react";
import ChatMessage from "./ChatMessage"; // Assuming ChatMessage is in the same directory

const ChatWindow = ({ messages }) => {
  const messagesEndRef = useRef(null);

  // Auto-scroll to the bottom when messages update
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]); // Dependency on messages array

  return (
    <div className="flex-1 overflow-y-auto p-4 flex flex-col">
      {messages.map((msg) => (
        <ChatMessage
          key={msg.id} // Use the unique ID provided by useChat hook
          sender={msg.sender}
          text={msg.text}
          isStreaming={msg.isStreaming || false} // Ensure it's a boolean
        />
      ))}
      <div ref={messagesEndRef} /> {/* For auto-scrolling */}
    </div>
  );
};

export default ChatWindow;
