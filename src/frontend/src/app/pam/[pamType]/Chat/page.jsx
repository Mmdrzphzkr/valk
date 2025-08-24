// app/pam/[pamType]/Chat/page.jsx
"use client";

import React from "react";
import ChatContainer from "@/components/Chat/ChatContainer";
import useChat from "@/hooks/useChat";
import { Toaster } from "react-hot-toast";

const ChatPage = ({ params }) => {
  const { pamType } = params;

  // Ensure pamType is a string (Next.js params can be string or array)
  const pamTypeStr =
    typeof pamType === "string"
      ? pamType
      : Array.isArray(pamType)
        ? pamType[0]
        : "";

  // Destructure all states and functions from the useChat hook
  const { messages, loading, error, sendMessage, pamData, isStreaming } =
    useChat({
      pamType: pamTypeStr,
    });

  return (
    <>
      <ChatContainer
        error={error} // Pass error (though toasts handle display)
        pamData={pamData}
        loading={loading} // Initial PAM data loading
        messages={messages} // Full array including streaming message
        sendMessage={sendMessage}
        isStreaming={isStreaming} // Pass the streaming state to ChatContainer
      />
      {/* The Toaster component should be at a high level in your app */}
      <Toaster
        gutter={8}
        position="top-center"
        reverseOrder={false}
        toastOptions={{
          className: "",
          duration: 3000,
          style: {
            background: "#363636",
            color: "#fff",
          },
          success: {
            duration: 3000,
            theme: {
              primary: "green",
              secondary: "black",
            },
          },
          error: {
            duration: 5000,
            theme: {
              primary: "red",
              secondary: "white",
            },
          },
        }}
      />
    </>
  );
};

export default ChatPage;
