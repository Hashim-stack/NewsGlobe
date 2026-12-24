import { Alert, Snackbar } from "@mui/material";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api, errorText } from "./api";

const Ctx = createContext(null);
export const useApp = () => useContext(Ctx);

export function AppProvider({ children }) {
  const [state, setState] = useState({ loading: true, user: null, countries: [], categories: [], publishers: [], saved: [] });
  const [toast, setToast] = useState(null);
  const notify = useCallback((message, severity = "success") => setToast({ message, severity }), []);
  const fail = useCallback((e) => notify(errorText(e), "error"), [notify]);

  const refresh = useCallback(async () => {
    try {
      const [prefs, mine, saved] = await Promise.all([api.get("/users/me/preferences"), api.get("/users/me/countries"), api.get("/users/me/bookmarks/ids")]);
      setState({ loading: false, ...prefs.data, countries: mine.data, saved: saved.data });
    } catch (e) {
      setState({ loading: false, user: null, countries: [], categories: [], publishers: [], saved: [] });
      if (e.response?.status !== 401) fail(e);
    }
  }, [fail]);

  useEffect(() => { refresh(); }, [refresh]);
  // React only while someone looks signed in, and only once: the reload itself gets 401s that must not start another.
  const signedIn = useRef(false);
  useEffect(() => { signedIn.current = !!state.user; }, [state.user]);
  useEffect(() => {
    const ended = () => {
      if (!signedIn.current) return;
      signedIn.current = false;
      refresh();
    };
    window.addEventListener("session-ended", ended);
    return () => window.removeEventListener("session-ended", ended);
  }, [refresh]);

  const saveCountries = async (codes) => {
    const { data } = await api.put("/users/me/countries", { countries: codes });
    setState((s) => ({ ...s, countries: data }));
  };
  const savePrefs = async (patch) => {
    const { data } = await api.put("/users/me/preferences", patch);
    setState((s) => ({ ...s, ...data }));
  };
  const toggleSaved = async (id) => {
    const on = state.saved.includes(id);
    try {
      await api[on ? "delete" : "put"](`/users/me/bookmarks/${id}`);
      setState((s) => ({ ...s, saved: on ? s.saved.filter((x) => x !== id) : [...s.saved, id] }));
      notify(on ? "Removed from saved stories" : "Story saved");
    } catch (e) { fail(e); }
  };
  const logout = async () => { await api.post("/auth/logout"); await refresh(); };

  return (
    <Ctx.Provider value={{ ...state, refresh, saveCountries, savePrefs, toggleSaved, logout, notify, fail }}>
      {children}
      <Snackbar open={!!toast} autoHideDuration={5000} onClose={(_, r) => r !== "clickaway" && setToast(null)}>
        {toast ? <Alert severity={toast.severity} variant="filled" onClose={() => setToast(null)}>{toast.message}</Alert> : <span />}
      </Snackbar>
    </Ctx.Provider>
  );
}
