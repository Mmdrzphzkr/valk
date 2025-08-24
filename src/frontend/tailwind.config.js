/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}", // If using Next.js 13+ App Router
    "./pages/**/*.{js,ts,jsx,tsx,mdx}", // If using Next.js Pages Router
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    // Add any other directories where you use Tailwind classes, e.g.,
    "./src/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Define your custom colors here
        "my-primary-blue": "#2A9D8F", // Example from "Calm & Professional" palette
        "my-secondary-blue": "#457B9D",
        "my-neutral-gray": "#E0E0E0",
        "my-text-charcoal": "#343A40",
        "my-accent-peach": "#F4A261",

        // Or for "Energetic & Approachable"
        "vibrant-teal": "#00BFB2",
        "sunny-yellow": "#FFD166",
        // ... and so on
      },
    },
  },
  plugins: [require("@tailwindcss/typography")],
};
