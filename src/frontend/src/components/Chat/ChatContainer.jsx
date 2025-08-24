// components/Chat/ChatContainer.jsx
import React from "react";
import ChatWindow from "./ChatWindow";
import ChatInput from "./ChatInput";
// No need to import toast or Toaster here, they are in the root ChatPage now.

const ChatContainer = ({
  messages,
  loading,
  error,
  sendMessage,
  pamData,
  isStreaming,
}) => {
  return (
    <div className="flex flex-col h-full">
      {pamData && (
        <div className="bg-gray-100 p-4">
          <h2 className="text-lg font-semibold">{pamData.name}</h2>
          <p className="text-gray-700">{pamData.intro_text}</p>
        </div>
      )}

      {/* ChatWindow will now receive the full 'messages' array,
          which includes the actively streaming message. */}
      <ChatWindow messages={messages} />

      {/* ChatInput should be disabled if an initial load is ongoing OR if streaming */}
      <ChatInput
        onSendMessage={sendMessage}
        isLoading={loading || isStreaming}
      />

      {/* Error toasts are handled by useChat, so no need for this specific line here.
          The 'error' prop can be used for displaying an error message directly in the UI if preferred. */}
      {/* {error && toast.error(`Submission failed: ${error}`)} */}
    </div>
  );
};

export default ChatContainer;
