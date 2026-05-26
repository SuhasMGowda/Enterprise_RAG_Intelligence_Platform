import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        panel: "#121820",
        panel2: "#18212c",
        line: "#283341",
        accent: "#38bdf8",
        good: "#22c55e",
        warn: "#f59e0b"
      }
    }
  },
  plugins: []
};

export default config;
