const tokens = require("./src/design-tokens.json");

function palette(light) {
  const colors = light ? tokens.light : tokens.dark;
  return {
    "color-scheme": light ? "light" : "dark",
    primary: colors.primary,
    secondary: colors.muted,
    accent: colors.accent,
    neutral: colors.elevated,
    "neutral-content": colors.text, "secondary-content": colors.text,
    "base-100": colors.surface, "base-200": colors.canvas,
    "base-300": colors.border, "base-content": colors.text,
    info: light ? "#185DB1" : "#88BCFF", success: light ? "#087551" : "#63D9AE",
    warning: light ? "#904900" : "#FFC265", error: light ? "#B42336" : "#FF8590",
    ...Object.fromEntries(["primary","info","success","warning","error"].map(key => [key+"-content",light ? "#FFFFFF" : "#08090B"])),
    "accent-content": "#08090B",
    "--rounded-box": "1rem", "--rounded-btn": ".625rem",
  };
}

module.exports = {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        gunmetal: { 950: "#1B2029", 900: "#222833", 800: "#2B3240", 700: "#3A4352" },
        concrete: "#B9B3A8",
        saffron: "#FFB800",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        devanagari: ["Mukta", '"Noto Sans Devanagari"', "ui-sans-serif", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [require("daisyui")],
  daisyui: {
    themes: [{ sandeshvani: palette(false) }, { daylight: palette(true) }],
    darkTheme: "sandeshvani",
    base: true,
    styled: true,
    utils: true,
  },
};

