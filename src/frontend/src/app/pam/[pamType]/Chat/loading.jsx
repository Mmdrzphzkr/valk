import React from "react";

const ChatLoading = () => {
  return (
    <div className="flex flex-col items-center justify-center min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 text-gray-800 p-6">
      <div className="bg-white p-6 rounded-3xl shadow-lg border border-gray-200">
        <div className="flex items-end space-x-2">
          <div className="w-8 h-8 rounded-full bg-blue-300 flex items-center justify-center text-white text-sm font-bold">
            AI
          </div>
          <div className="bg-blue-100 px-4 py-3 rounded-t-xl rounded-br-xl shadow-inner flex items-center space-x-1">
            <span className="sr-only">AI is thinking...</span>
            <div className="w-2 h-2 bg-blue-500 rounded-full animate-bounce-delay-1"></div>
            <div className="w-2 h-2 bg-blue-500 rounded-full animate-bounce-delay-2"></div>
            <div className="w-2 h-2 bg-blue-500 rounded-full animate-bounce-delay-3"></div>
          </div>
        </div>
      </div>
      <p className="mt-8 text-2xl font-extrabold text-blue-700 tracking-wide animate-fade-in-up">
        Preparing your conversation...
      </p>
      <p className="mt-2 text-md text-gray-600 animate-fade-in-up delay-200">
        Just a moment while we connect you to the pam.
      </p>
    </div>
  );
};

export default ChatLoading;
