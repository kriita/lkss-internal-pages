import { createTheme } from "@mui/material/styles";

export const lkssTheme = createTheme({
  cssVariables: {
    colorSchemeSelector: "data-mui-color-scheme",
  },
  colorSchemes: {
    light: {
      palette: {
        primary: {
          main: "#132238",
          light: "#294670",
          dark: "#0b1626",
          contrastText: "#ffffff",
        },
        secondary: {
          main: "#b88c2e",
          contrastText: "#ffffff",
        },
        background: {
          default: "#f5f2ea",
          paper: "#fdfcf9",
        },
        divider: "#e3dccb",
        text: {
          primary: "#1c2128",
          secondary: "#575e6a",
        },
      },
    },
    dark: {
      palette: {
        primary: {
          main: "#e3bf66",
          light: "#f0cf7d",
          dark: "#b88c2e",
          contrastText: "#0e121a",
        },
        secondary: {
          main: "#90b4e8",
          contrastText: "#0e121a",
        },
        background: {
          default: "#0e121a",
          paper: "#161c28",
        },
        divider: "#2a3447",
        text: {
          primary: "#ece8df",
          secondary: "#9aa3b2",
        },
      },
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
        elevation: 0,
      },
      styleOverrides: {
        root: ({ theme }) => ({
          border: `1px solid ${(theme.vars || theme).palette.divider}`,
          boxShadow: "0 1px 3px rgba(19, 34, 56, 0.06)",
          ...theme.applyStyles("dark", {
            boxShadow: "0 2px 8px rgba(0, 0, 0, 0.35)",
          }),
        }),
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
