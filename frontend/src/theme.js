import { createTheme } from "@mui/material";

export const serif = '"Source Serif 4 Variable", Georgia, serif';
export const sans = '"Inter Variable", system-ui, sans-serif';
export const ink = "#17191c";
export const rule = "#c9ccd0";
export const press = "#123a5e";

const heading = { fontFamily: serif, fontWeight: 700, lineHeight: 1.2 };

export const makeTheme = (mode) => createTheme({
  palette: mode === "dark" ? {
    mode, primary: { main: "#9cc3ee" }, error: { main: "#f2938c" },
    background: { default: "#14161a", paper: "#1b1e23" }, text: { primary: "#e8e8e4", secondary: "#a7adb6" }, divider: "#3a3f47",
  } : {
    mode, primary: { main: press }, error: { main: "#b3261e" },
    background: { default: "#fbfbf9", paper: "#ffffff" }, text: { primary: ink, secondary: "#545a63" }, divider: rule,
  },
  shape: { borderRadius: 2 },
  typography: {
    fontFamily: sans,
    h1: { ...heading, fontSize: "clamp(2rem, 4vw, 2.75rem)" }, h2: { ...heading, fontSize: "1.6rem" },
    h3: { ...heading, fontSize: "1.25rem" }, h4: { ...heading, fontSize: "1.05rem" },
    button: { textTransform: "none", fontWeight: 600 },
  },
  components: {
    MuiButton: { defaultProps: { disableElevation: true } },
    MuiPaper: { defaultProps: { elevation: 0 }, styleOverrides: { root: { backgroundImage: "none" } } },
    MuiDialog: { styleOverrides: { paper: { border: `1px solid ${rule}` } } },
  },
});
