import { createTheme, type PaletteMode } from "@mui/material/styles";

export function buildLkssTheme(mode: PaletteMode) {
  const isDark = mode === "dark";

  return createTheme({
    palette: {
      mode,
      primary: {
        main: isDark ? "#e3bf66" : "#132238",
        light: isDark ? "#f0cf7d" : "#294670",
        dark: isDark ? "#b88c2e" : "#0b1626",
        contrastText: isDark ? "#0e121a" : "#ffffff",
      },
      secondary: {
        main: isDark ? "#90b4e8" : "#b88c2e",
        contrastText: isDark ? "#0e121a" : "#ffffff",
      },
      background: {
        default: isDark ? "#0e121a" : "#f5f2ea",
        paper: isDark ? "#161c28" : "#fdfcf9",
      },
      divider: isDark ? "#2a3447" : "#e3dccb",
      text: {
        primary: isDark ? "#ece8df" : "#1c2128",
        secondary: isDark ? "#9aa3b2" : "#575e6a",
      },
    },
    shape: {
      borderRadius: 12,
    },
    typography: {
      fontFamily: '"Plus Jakarta Sans", system-ui, -apple-system, sans-serif',
      h4: {
        fontFamily: '"Fraunces", Georgia, serif',
        fontWeight: 600,
      },
      h5: {
        fontFamily: '"Fraunces", Georgia, serif',
        fontWeight: 600,
      },
      h6: {
        fontFamily: '"Fraunces", Georgia, serif',
        fontWeight: 600,
      },
      button: {
        textTransform: "none",
        fontWeight: 600,
      },
    },
    components: {
      MuiButton: {
        defaultProps: {
          disableElevation: false,
        },
        styleOverrides: {
          root: {
            borderRadius: 9999,
          },
        },
      },
      MuiCard: {
        defaultProps: {
          elevation: isDark ? 2 : 1,
        },
        styleOverrides: {
          root: {
            border: isDark ? "1px solid #2a3447" : "1px solid #e3dccb",
          },
        },
      },
      MuiPaper: {
        styleOverrides: {
          root: {
            backgroundImage: "none",
          },
        },
      },
      MuiChip: {
        styleOverrides: {
          root: {
            fontWeight: 600,
          },
        },
      },
    },
  });
}
