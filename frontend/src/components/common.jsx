import { Alert, Box, Button, CircularProgress, Typography } from "@mui/material";
import { useCallback, useEffect, useState } from "react";
import { api, errorText } from "../api";

export const Flag = ({ code, size = 16 }) => (
  <span className={`fi fi-${code.toLowerCase()}`} aria-hidden="true" style={{ width: size * 1.33, height: size, display: "inline-block" }} />
);

/** GET helper that ignores stale responses. */
export function useFetch(url, params) {
  const key = url ? url + JSON.stringify(params || {}) : null;
  const [state, setState] = useState({ key: null, data: null, error: null });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!url) return;
    let live = true;
    api.get(url, { params }).then(
      (r) => live && setState({ key, data: r.data, error: null }),
      (e) => live && setState({ key, data: null, error: errorText(e) }),
    );
    return () => { live = false; };
  }, [key, tick]); // eslint-disable-line
  const reload = useCallback(() => setTick((t) => t + 1), []);
  const current = state.key === key;
  return { data: current ? state.data : null, error: current ? state.error : null, loading: !!url && !current, reload };
}

export const Loading = () => <Box sx={{ py: 6, textAlign: "center" }}><CircularProgress aria-label="Loading" /></Box>;
export const Empty = ({ children }) => <Typography color="text.secondary" sx={{ py: 4 }}>{children}</Typography>;
export const Failed = ({ error, retry }) => (
  <Alert severity="error" sx={{ my: 2 }} action={retry && <Button color="inherit" size="small" onClick={retry}>Try again</Button>}>{error}</Alert>
);
export function Async({ state, children }) {
  if (state.error) return <Failed error={state.error} retry={state.reload} />;
  if (!state.data) return <Loading />;
  return children(state.data);
}
