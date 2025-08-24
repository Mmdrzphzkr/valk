import "./global.css";
import "katex/dist/katex.min.css";

import React from "react";

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        <div className="flex flex-col h-screen">
          <header className="bg-blue-500 text-white p-4">
            <h1 className="text-2xl font-semibold">Pamaro Chat</h1>
          </header>

          <main className="flex-grow overflow-y-auto h-screen">{children}</main>

          <footer className="bg-gray-200 p-4 text-center">
            <p>&copy; 2025 Pamaro Chat. All rights reserved.</p>
          </footer>
        </div>
      </body>
    </html>
  );
}
