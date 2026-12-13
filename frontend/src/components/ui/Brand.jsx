import { useState } from "react";

export function ThemeSwitch() {
  const [light, setLight] = useState(() => document.documentElement.dataset.theme === "daylight");
  const label = light ? "Use dark theme" : "Use light theme";
  return <button type="button" className="btn btn-ghost btn-circle" title={label} aria-label={label} onClick={() => {
    const theme = light ? "sandeshvani" : "daylight";
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("sv-theme", theme); } catch { /* Session only */ }
    setLight(!light);
  }}>
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true">
      {light ? <path d="M21 14A9 9 0 0 1 10 3a9 9 0 1 0 11 11Z"/> : <><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1"/></>}
    </svg>
  </button>;
}

export function Brand() {
  return <span className="brand"><img width="32" height="32" alt="" src="/favicon.svg"/><span>SandeshVani</span></span>;
}
