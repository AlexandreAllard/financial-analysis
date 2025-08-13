"use client";

import { useEffect, useState } from "react";

export function ThemeToggle() {
  const [theme, setTheme] = useState<string>("auto");

  // Initialize from localStorage
  useEffect(() => {
    try {
      const saved = localStorage.getItem("theme");
      if (saved === "light" || saved === "dark" || saved === "auto") {
        setTheme(saved);
      }
    } catch {}
  }, []);

  // Apply and persist
  useEffect(() => {
    const html = document.documentElement;
    if (theme === "dark") {
      html.setAttribute("data-theme", "dark");
    } else if (theme === "light") {
      html.setAttribute("data-theme", "light");
    } else {
      html.removeAttribute("data-theme");
    }
    try { localStorage.setItem("theme", theme); } catch {}
  }, [theme]);

  return (
    <div className="flex items-center gap-2">
      <span className="text-sm muted">Theme</span>
      <select
        value={theme}
        onChange={(e) => setTheme(e.target.value)}
        className="px-2 py-1 rounded field"
      >
        <option value="auto">Auto</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </div>
  );
} 