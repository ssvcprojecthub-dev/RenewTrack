/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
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
