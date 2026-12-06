import type { Config } from "tailwindcss";

// Palette: deep teal-ink navigation, cool paper surfaces, one confident teal accent, amber/rose reserved for warnings.
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./features/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { 950: "#0c1d22", 900: "#10262c", 800: "#17343b", 700: "#21474f", 300: "#9db9bd" },
        paper: { DEFAULT: "#f3f5f6", card: "#ffffff", line: "#dfe5e7" },
        accent: { DEFAULT: "#0d7c86", dark: "#0a626b", soft: "#e2f2f3" },
        text: { DEFAULT: "#18262b", muted: "#5b6f75" },
      },
      fontFamily: { sans: ["'Segoe UI'", "Inter", "system-ui", "-apple-system", "Roboto", "sans-serif"] },
    },
  },
  plugins: [],
};
export default config;
