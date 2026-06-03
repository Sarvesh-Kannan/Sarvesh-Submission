import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#000000",
        panel: "#06090a",
        panel2: "#0a1310",
        line: "#13261d",
        vital: { DEFAULT: "#3df58b", bright: "#7dffbb", dim: "#1c6b45" },
        warn: { DEFAULT: "#ffb020", soft: "#ffd27a" },
        crit: { DEFAULT: "#ff3b5c", soft: "#ff7d93" },
        info: { DEFAULT: "#39d0ff" },
        mut: "#5f7a6c",
      },
      fontFamily: {
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        serif: ["var(--font-serif)", "Georgia", "serif"],
      },
      boxShadow: {
        vital: "0 0 0 1px rgba(61,245,139,0.25), 0 0 24px -6px rgba(61,245,139,0.45)",
        crit: "0 0 0 1px rgba(255,59,92,0.35), 0 0 22px -6px rgba(255,59,92,0.5)",
      },
    },
  },
  plugins: [],
};

export default config;
