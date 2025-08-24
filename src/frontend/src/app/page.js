import Link from "next/link";

export default function HomePage() {
  const defaultPamType = "backend";

  return (
    <div className="flex flex-col items-center justify-center h-full bg-gray-100">
      <h1>Welcome to the Pamaro Chat App!</h1>
      <p>Please select a pamaro type to start chatting.</p>
      <Link href={`/pam/${defaultPamType}/Chat`}>
        <button className="bg-blue-500 text-white px-4 py-2 rounded hover:bg-blue-600 transition-colors">
          Start Chat with Default Pamaro
        </button>
      </Link>
    </div>
  );
}
