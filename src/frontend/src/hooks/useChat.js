// hooks/useChat.js
import { useState, useEffect, useCallback, useRef } from "react";
import { getPamType, postQuestion } from "@/lib/api";
import toast from "react-hot-toast";

const useChat = ({ pamType }) => {
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [pamData, setPamData] = useState(null);
  const [isStreaming, setIsStreaming] = useState(false);

  const currentBotMessageIdRef = useRef(null);
  const accumulatedBotResponseRef = useRef(""); // Use a ref to accumulate for efficiency

  useEffect(() => {
    const fetchPamData = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await getPamType(pamType);
        setPamData(data);
      } catch (err) {
        console.error("Error fetching PAM data:", err);
        setError(err.message || "Failed to load PAM data.");
        toast.error(err.message || "Failed to load PAM data.");
      } finally {
        setLoading(false);
      }
    };

    fetchPamData();
  }, [pamType]);

  const sendMessage = useCallback(
    async (text) => {
      setError(null);
      const sendingToastId = toast.loading("Sending message...");

      const userMessage = {
        sender: "user",
        text: text,
        id: Date.now() + "-user",
      };
      setMessages((prevMessages) => [...prevMessages, userMessage]);

      const newBotMessageId = Date.now();
      currentBotMessageIdRef.current = newBotMessageId;
      accumulatedBotResponseRef.current = "";

      const initialBotMessage = {
        sender: "bot",
        text: "",
        isStreaming: true,
        id: newBotMessageId,
      };
      setMessages((prevMessages) => [...prevMessages, initialBotMessage]);

      setIsStreaming(true);

      try {
        const onDataCallback = (data) => {
          // Add newline only if the data doesn't already end with one
          const shouldAddNewline = !data.endsWith("\n");
          accumulatedBotResponseRef.current +=
            data + (shouldAddNewline ? "\n" : "");
        };

        await postQuestion(pamType, text, onDataCallback);

        setMessages((prevMessages) =>
          prevMessages.map((msg) =>
            msg.id === currentBotMessageIdRef.current
              ? { ...msg, isStreaming: false }
              : msg
          )
        );
        toast.success("Response received!", { id: sendingToastId });
      } catch (err) {
        console.error("Error sending message:", err);
        setError(err.message || "Failed to send message.");
        toast.error(err.message || "Failed to send message.", {
          id: sendingToastId,
        });

        setMessages((prevMessages) =>
          prevMessages.filter(
            (msg) =>
              msg.id !== currentBotMessageIdRef.current || !msg.isStreaming
          )
        );
      } finally {
        setIsStreaming(false);
      }
    },
    [pamType]
  );

  // This useEffect will update the message in state frequently.
  // We use a separate useEffect so that `onDataCallback` can just
  // append to the ref and not trigger a state update on every micro-chunk,
  // which can be more performant for very rapid streams.
  useEffect(() => {
    let animationFrameId;
    const updateMessage = () => {
      if (
        currentBotMessageIdRef.current &&
        accumulatedBotResponseRef.current !==
          messages.find((m) => m.id === currentBotMessageIdRef.current)?.text
      ) {
        setMessages((prevMessages) =>
          prevMessages.map((msg) =>
            msg.id === currentBotMessageIdRef.current
              ? { ...msg, text: accumulatedBotResponseRef.current }
              : msg
          )
        );
      }
      animationFrameId = requestAnimationFrame(updateMessage);
    };

    if (isStreaming) {
      animationFrameId = requestAnimationFrame(updateMessage);
    }

    return () => {
      cancelAnimationFrame(animationFrameId);
    };
  }, [isStreaming, messages]); // Depend on messages to prevent stale closure issues

  return {
    messages,
    loading,
    error,
    sendMessage,
    pamData,
    isStreaming,
  };
};

export default useChat;
