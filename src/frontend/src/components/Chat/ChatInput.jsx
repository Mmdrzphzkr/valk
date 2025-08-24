// components/Chat/ChatInput.jsx
import React, { useState } from "react";

const ChatInput = ({ onSendMessage, isLoading }) => {
  const [input, setInput] = useState("");

  const handleSubmit = (e) => {
    e.preventDefault();
    if (input.trim() && !isLoading) {
      // Ensure input is not empty and not loading
      onSendMessage(input);
      setInput(""); // Clear input after sending
    }
  };

  return (
    <form onSubmit={handleSubmit} className="p-4 flex bg-white border-t">
      <input
        type="text"
        value={input}
        onChange={(e) => setInput(e.target.value)}
        placeholder={isLoading ? "Please wait..." : "Type your message..."}
        className="flex-1 p-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
        disabled={isLoading} // Disable input when loading or streaming
      />
      <button
        type="submit"
        className="ml-2 px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 disabled:opacity-50"
        disabled={isLoading || !input.trim()} // Disable if loading or input is empty
      >
        {isLoading ? "Sending..." : "Send"}
      </button>
    </form>
  );
};

export default ChatInput;
