import React from "react";
import { CssBaseline } from "@mui/material";
import { ThemeProvider, useColorScheme } from "@mui/material/styles";

import { lkssTheme } from "../theme";

export const ThemeModeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  return (
    <ThemeProvider theme={lkssTheme} defaultMode="system" noSsr disableTransitionOnChange>
      <CssBaseline />
      {children}
    </ThemeProvider>
  );
};

export function useThemeMode() {
  const { mode, systemMode, setMode } = useColorScheme();
  const resolvedMode = mode === "system" ? (systemMode ?? "light") : (mode ?? "light");
  const toggleMode = () => {
    setMode(resolvedMode === "dark" ? "light" : "dark");
  };
  return {
    mode: mode ?? "system",
    resolvedMode,
    setMode,
    toggleMode,
  };
}
