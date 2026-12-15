/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          '"Inter"',
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          '"Segoe UI"',
          "Roboto",
          "sans-serif",
        ],
      },
      colors: {
        brand: {
          // Design system: Primary #2563EB on a navy shell.
          50: "#eff6ff",
          100: "#dbeafe",
          600: "#2563eb",
          700: "#1d4ed8",
          800: "#162a52",
          900: "#0d1b3a",
        },
        canvas: "#f5f7fb",
        // Status colours — always paired with a text label (never colour alone, PRD §12.3)
        status: {
          expired: "#b42318",
          exp7: "#c4320a",
          exp30: "#b54708",
          exp90: "#1d4ed8",
          healthy: "#067647",
          archived: "#475467",
        },
      },
    },
  },
  plugins: [],
};
