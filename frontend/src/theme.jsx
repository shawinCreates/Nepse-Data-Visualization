import { createContext, useCallback, useContext, useEffect, useState } from "react";

const THEME_KEY = "smartchart.theme";

const ThemeContext = createContext({ theme: "dark", toggle: () => {} });

function readInitialTheme() {
  try {
    return localStorage.getItem(THEME_KEY) || "dark";
  } catch {
    return "dark";
  }
}

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(readInitialTheme);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    const themeColor = document.querySelector('meta[name="theme-color"]');
    if (themeColor) {
      themeColor.setAttribute("content", theme === "dark" ? "#05080a" : "#0b3d2e");
    }
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // ignore persistence errors
    }
  }, [theme]);

  const toggle = useCallback(() => {
    setTheme((t) => (t === "dark" ? "light" : "dark"));
  }, []);

  return (
    <ThemeContext.Provider value={{ theme, toggle }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}
