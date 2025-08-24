// lib/api.js

const API_BASE_URL = process.env.NEXT_PUBLIC_PROJECT_URL;

// Helper to handle API errors and extract messages
const handleApiError = async (response) => {
  let errorMessage = `HTTP error! status: ${response.status}`;
  try {
    const errorData = await response.json();
    if (errorData && errorData.message) {
      errorMessage = errorData.message;
    } else if (response.statusText) {
      errorMessage = response.statusText; // Fallback to status text if no JSON message
    }
  } catch (e) {
    // If response is not JSON or cannot be parsed
    errorMessage = `${response.status} - ${response.statusText || "Unknown Error"}`;
  }
  throw new Error(errorMessage);
};

export const getPamType = async (pamType) => {
  const apiKey = "0wu9L7xAWcKXgxwx0iBA7BchJ0r4W7"; // Secure this key!

  const response = await fetch(`${API_BASE_URL}/pam_type/typeone/`, {
    headers: {
      Authorization: apiKey,
    },
  });

  if (!response.ok) {
    await handleApiError(response);
  }

  return await response.json();
};

export const postQuestion = async (
  pamType = "typeone",
  question,
  onDataCallback
) => {
  const apiKey = "123"; // Secure this key!

  const response = await fetch(`${API_BASE_URL}/api/v1/${pamType}/answer/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-KEY": apiKey,
    },
    body: JSON.stringify({ question }),
  });

  if (!response.ok) {
    await handleApiError(response);
  }

  const reader = response.body?.getReader();
  if (!reader) {
    throw new Error("Response body is not a readable stream.");
  }

  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { value, done } = await reader.read();

      if (done) {
        // Process any remaining data in buffer
        if (buffer.trim()) {
          onDataCallback(buffer);
        }
        break;
      }

      buffer += decoder.decode(value, { stream: true });

      // Process lines
      const lines = buffer.split("\n");
      buffer = lines.pop() || ""; // Keep incomplete line in buffer

      for (const line of lines) {
        if (line.startsWith("data:")) {
          const data = line.substring(5).trimStart();
          onDataCallback(data);
        } else if (line.trim() !== "") {
          // Treat non-empty lines that don't start with "data:" as content
          onDataCallback(line);
        } else {
          // Empty line - treat as newline for markdown
          onDataCallback("\n");
        }
      }
    }
  } catch (error) {
    console.error("Error reading response stream:", error);
    throw error;
  } finally {
    reader.releaseLock();
  }
};

