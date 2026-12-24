import "@fontsource-variable/inter";
import "@fontsource-variable/source-serif-4";
import "flag-icons/css/flag-icons.min.css";
import "./styles.css";
import { Alert, Button, Container, CssBaseline, ThemeProvider, Typography } from "@mui/material";
import { lazy, StrictMode, Suspense, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useParams, useSearchParams } from "react-router-dom";
import { Loading } from "./components/common";
import Header from "./components/Header";
import Listing from "./components/Listing";
import { AppProvider, useApp } from "./context";
import { Auth, Onboarding, Profile } from "./pages/Account";
import Article from "./pages/Article";
import Countries, { CountryPage } from "./pages/Countries";
import Home from "./pages/Home";
import { api } from "./api";
import { ColorMode } from "./mode";
import { Compare, Coverage, Forgot, Reset, Saved, Unsubscribe, Verify } from "./pages/More";
import { makeTheme } from "./theme";

const Admin = lazy(() => import("./admin/Admin"));

const Title = ({ children }) => <Typography variant="h1" sx={{ pt: 3 }}>{children}</Typography>;
const World = () => <><Title>World</Title><Listing url="/news" title="World" /></>;
function Category() {
  const { slug } = useParams();
  const name = slug[0].toUpperCase() + slug.slice(1);
  return <><Title>{name}</Title><Listing key={slug} url="/news" params={{ category: slug }} title={name} showCategory={false} /></>;
}
function Search() {
  const q = useSearchParams()[0].get("q") || "";
  return <><Title>Results for “{q}”</Title><Listing url="/news" params={{ q }} title={`Results for ${q}`} /></>;
}

function Site() {
  const { user, notify, fail } = useApp();
  if (user && !user.onboarded && window.location.pathname === "/") return <Navigate to="/onboarding" replace />;
  return (
    <>
      <Header />
      <Container maxWidth="lg" component="main" sx={{ pb: 6 }}>
        {user && !user.email_verified && (
          <Alert severity="info" sx={{ mt: 2 }} action={<Button color="inherit" size="small"
            onClick={() => api.post("/auth/resend").then(() => notify("Confirmation email sent"), fail)}>Send again</Button>}>
            Confirm your email address using the link we sent to {user.email}.
          </Alert>
        )}
        <Outlet />
      </Container>
    </>
  );
}

function Root() {
  const { loading } = useApp();
  if (loading) return <Loading />;
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/admin/*" element={<Admin />} />
        <Route element={<Site />}>
          <Route path="/" element={<Home />} />
          <Route path="/world" element={<World />} />
          <Route path="/countries" element={<Countries />} />
          <Route path="/country/:slug" element={<CountryPage />} />
          <Route path="/category/:slug" element={<Category />} />
          <Route path="/search" element={<Search />} />
          <Route path="/article/:id" element={<Article />} />
          <Route path="/login" element={<Auth key="login" mode="login" />} />
          <Route path="/register" element={<Auth key="register" mode="register" />} />
          <Route path="/onboarding" element={<Onboarding />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/saved" element={<Saved />} />
          <Route path="/compare" element={<Compare />} />
          <Route path="/article/:id/compare" element={<Coverage />} />
          <Route path="/forgot-password" element={<Forgot />} />
          <Route path="/reset-password" element={<Reset />} />
          <Route path="/verify" element={<Verify />} />
          <Route path="/unsubscribe" element={<Unsubscribe />} />
          <Route path="*" element={<Title>Page not found</Title>} />
        </Route>
      </Routes>
    </Suspense>
  );
}

function initialMode() {
  try { const stored = localStorage.getItem("mode"); if (stored) return stored; } catch { /* storage blocked */ }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function App() {
  const [mode, setMode] = useState(initialMode);
  useEffect(() => { document.documentElement.dataset.mode = mode; }, [mode]);
  const toggleMode = () => {
    const next = mode === "dark" ? "light" : "dark";
    setMode(next);
    try { localStorage.setItem("mode", next); } catch { /* storage blocked */ }
  };
  return (
    <ColorMode.Provider value={{ mode, toggleMode }}>
      <ThemeProvider theme={makeTheme(mode)}>
        <CssBaseline />
        <BrowserRouter><AppProvider><Root /></AppProvider></BrowserRouter>
      </ThemeProvider>
    </ColorMode.Provider>
  );
}

createRoot(document.getElementById("root")).render(<StrictMode><App /></StrictMode>);

if ("serviceWorker" in navigator && import.meta.env.PROD) navigator.serviceWorker.register("/sw.js").catch(() => {});
