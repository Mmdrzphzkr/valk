// // components/Chat/ChatMessage.jsx
// import React, { useState, useEffect, useMemo } from "react";
// import ReactMarkdown from "react-markdown";
// import remarkGfm from "remark-gfm";
// import dynamic from "next/dynamic";

// const DynamicSyntaxHighlighter = dynamic(
//   () =>
//     import("react-syntax-highlighter").then((mod) => {
//       if (mod && mod.Prism) {
//         return mod.Prism;
//       }
//       console.warn("SyntaxHighlighter: Prism component not found.");
//       return () => null;
//     }),
//   { ssr: false, loading: () => <p>Loading code...</p> }
// );

// const DynamicCodeStyle = dynamic(
//   () =>
//     import("react-syntax-highlighter/dist/cjs/styles/prism").then((mod) => {
//       console.log("Available styles:", Object.keys(mod));
//       if (mod && mod.dark) {
//         return mod.dark;
//       }
//       console.warn("SyntaxHighlighter: Dark style not found.");
//       return {};
//     }),
//   { ssr: false }
// );

// const ChatMessage = ({ sender, text, isStreaming = false }) => {
//   const [highlighterLoaded, setHighlighterLoaded] = useState(false);
//   const [HighlighterComponent, setHighlighterComponent] = useState(null);
//   const [CodeStyle, setCodeStyle] = useState(null);
//   const [displayText, setDisplayText] = useState("");

//   // Handle text updates with proper Markdown formatting
//   useEffect(() => {
//     if (text) {
//       // Ensure proper spacing for Markdown elements
//       let formattedText = text;

//       // Add newlines before headers if missing
//       formattedText = formattedText.replace(/(^|\n)(#+\s)/g, "\n$2");

//       // Ensure double newlines before lists
//       formattedText = formattedText.replace(/(^|\n)(\d+\.|\*)\s/g, "\n\n$2 ");

//       setDisplayText(formattedText);
//     }
//   }, [text]);

//   useEffect(() => {
//     if (typeof window !== "undefined") {
//       Promise.all([DynamicSyntaxHighlighter, DynamicCodeStyle])
//         .then(([Highlighter, Style]) => {
//           setHighlighterComponent(() => Highlighter);
//           setCodeStyle(() => Style);
//           setHighlighterLoaded(true);
//         })
//         .catch((err) => {
//           console.error("Failed to load syntax highlighter components:", err);
//           setHighlighterLoaded(false);
//           setHighlighterComponent(() => () => <code>Error loading code.</code>);
//           setCodeStyle(() => ({}));
//         });
//     } else {
//       setHighlighterLoaded(false);
//       setHighlighterComponent(null);
//       setCodeStyle(null);
//     }
//   }, []);

//   const markdownComponents = useMemo(() => {
//     if (highlighterLoaded && HighlighterComponent && CodeStyle) {
//       return {
//         code({ node, inline, className, children, ...props }) {
//           const match = /language-(\w+)/.exec(className || "");
//           return !inline && match ? (
//             <HighlighterComponent
//               style={CodeStyle}
//               language={match[1]}
//               PreTag="div"
//               {...props}
//             >
//               {String(children).replace(/\n$/, "")}
//             </HighlighterComponent>
//           ) : (
//             <code className={className} {...props}>
//               {children}
//             </code>
//           );
//         },
//       };
//     }
//     return {};
//   }, [highlighterLoaded, HighlighterComponent, CodeStyle]);

//   return (
//     <div
//       className={`flex flex-col w-fit max-w-[80%] my-2 rounded-lg p-2 ${
//         sender === "user" ? "bg-green-200 ml-auto" : "bg-gray-200 mr-auto"
//       }`}
//     >
//       <div className="message-content break-words">
//         <ReactMarkdown
//           remarkPlugins={[remarkGfm]}
//           components={markdownComponents}
//           className="prose max-w-none" // Add prose class for better Markdown styling
//         >
//           {displayText}
//         </ReactMarkdown>
//         {isStreaming && sender === "bot" && (
//           <div className="typing-indicator flex space-x-1 mt-2">
//             <div className="w-2 h-2 rounded-full bg-gray-500 animate-bounce"></div>
//             <div
//               className="w-2 h-2 rounded-full bg-gray-500 animate-bounce"
//               style={{ animationDelay: "0.2s" }}
//             ></div>
//             <div
//               className="w-2 h-2 rounded-full bg-gray-500 animate-bounce"
//               style={{ animationDelay: "0.4s" }}
//             ></div>
//           </div>
//         )}
//       </div>
//     </div>
//   );
// };

// export default ChatMessage;
import React, { useState, useEffect, useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import dynamic from "next/dynamic";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";

// 1. Import specific dark theme directly
const DynamicSyntaxHighlighter = dynamic(
  () =>
    import("react-syntax-highlighter").then((mod) => {
      if (mod && mod.Prism) {
        return mod.Prism;
      }
      console.warn("SyntaxHighlighter: Prism component not found.");
      return () => null;
    }),
  { ssr: false, loading: () => <p className="text-gray-500">Loading code...</p> }
);

// 2. Use a specific dark theme (choose one from available options)
const DynamicCodeStyle = dynamic(
  () =>
    import("react-syntax-highlighter/dist/cjs/styles/prism/vsc-dark-plus").then(
      (mod) => mod.default
    ),
  { ssr: false }
);

const ChatMessage = ({ sender, text, isStreaming = false }) => {
  const [highlighterLoaded, setHighlighterLoaded] = useState(false);
  const [HighlighterComponent, setHighlighterComponent] = useState(null);
  const [CodeStyle, setCodeStyle] = useState(null);
  const [displayText, setDisplayText] = useState("");

  // Handle text updates with proper Markdown formatting
  useEffect(() => {
    if (text) {
      let formattedText = text
        .replace(/(^|\n)(#+\s)/g, "\n$2") // Headers
        .replace(/(^|\n)(\d+\.|\*)\s/g, "\n\n$2 "); // Lists
      setDisplayText(formattedText);
    }
  }, [text]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      Promise.all([DynamicSyntaxHighlighter, DynamicCodeStyle])
        .then(([Highlighter, Style]) => {
          setHighlighterComponent(() => Highlighter);
          setCodeStyle(() => Style);
          setHighlighterLoaded(true);
        })
        .catch((err) => {
          console.error("Failed to load syntax highlighter:", err);
          setHighlighterLoaded(false);
          setHighlighterComponent(() => () => (
            <code className="text-red-500">Error loading syntax highlighter</code>
          ));
        });
    }
  }, []);

  const markdownComponents = useMemo(() => {
    if (highlighterLoaded && HighlighterComponent && CodeStyle) {
      return {
        code({ node, inline, className, children, ...props }) {
          const match = /language-(\w+)/.exec(className || "");
          
          if (!inline && match) {
            return (
              <div className="my-3 rounded-md overflow-hidden">
                <HighlighterComponent
                  style={CodeStyle}
                  language={match[1]}
                  PreTag="div"
                  customStyle={{
                    backgroundColor: '#1e1e1e',
                    padding: '16px',
                    margin: 0,
                    fontSize: '0.9em',
                    borderRadius: '0.375rem'
                  }}
                  codeTagProps={{
                    style: {
                      color: '#f8f8f8',
                      fontFamily: 'monospace',
                      lineHeight: '1.5'
                    }
                  }}
                  {...props}
                >
                  {String(children).replace(/\n$/, "")}
                </HighlighterComponent>
              </div>
            );
          }
          
          return (
            <code 
              className={`bg-gray-700 text-gray-100 px-1.5 py-0.5 rounded ${className || ""}`}
              {...props}
            >
              {children}
            </code>
          );
        },
      };
    }
    return {};
  }, [highlighterLoaded, HighlighterComponent, CodeStyle]);

  return (
    <div
      className={`flex flex-col w-fit max-w-[80%] my-2 rounded-lg p-4 ${
        sender === "user" 
          ? "bg-green-100 ml-auto border border-green-200" 
          : "bg-gray-100 mr-auto border border-gray-200"
      }`}
    >
      <div className="message-content break-words">
        <ReactMarkdown
          remarkPlugins={[remarkGfm, remarkMath]}
          rehypePlugins={[rehypeKatex]}
          components={markdownComponents}
          className="prose max-w-none"
        >
          {displayText}
        </ReactMarkdown>
        
        {isStreaming && sender === "bot" && (
          <div className="typing-indicator flex space-x-1 mt-3">
            {[0, 0.2, 0.4].map((delay) => (
              <div
                key={delay}
                className="w-2 h-2 rounded-full bg-gray-400 animate-bounce"
                style={{ animationDelay: `${delay}s` }}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default ChatMessage;