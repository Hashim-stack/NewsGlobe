import { Alert, Box, Button, Pagination, Stack, TextField, Typography } from "@mui/material";
import { useState } from "react";
import { Link, Navigate, useParams, useSearchParams } from "react-router-dom";
import { api, errorText } from "../api";
import { ArticleCard, CardGrid } from "../components/articles";
import { Async, Empty, useFetch } from "../components/common";
import { useApp } from "../context";

/** A small form that posts once and shows the outcome. */
function Action({ title, children, button, run, done }) {
  const [state, setState] = useState({});
  const submit = async (e) => {
    e.preventDefault();
    setState({ busy: true });
    try { await run(); setState({ ok: true }); } catch (err) { setState({ error: errorText(err) }); }
  };
  return (
    <Stack component="form" onSubmit={submit} spacing={2} sx={{ maxWidth: 420, mx: "auto", py: 6 }}>
      <Typography variant="h1">{title}</Typography>
      {state.error && <Alert severity="error">{state.error}</Alert>}
      {state.ok ? <><Alert severity="success">{done}</Alert><Link className="textlink" to="/login">Go to sign in</Link></>
        : <>{children}<Button type="submit" variant="contained" disabled={state.busy}>{button}</Button></>}
    </Stack>
  );
}

export function Forgot() {
  const [email, setEmail] = useState("");
  return (
    <Action title="Reset your password" button="Send reset link" run={() => api.post("/auth/forgot", { email })}
      done="If an account exists for that email, a reset link is on its way. It works for 1 hour.">
      <TextField required type="email" label="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
    </Action>
  );
}

export function Reset() {
  const token = useSearchParams()[0].get("token") || "";
  const [password, setPassword] = useState("");
  const { refresh } = useApp();
  return (
    <Action title="Choose a new password" button="Save password" done="Password changed. Sign in with the new one."
      run={async () => { await api.post("/auth/reset", { token, password }); await refresh(); }}>
      <TextField required type="password" autoComplete="new-password" label="New password" value={password}
        helperText="At least 10 characters, not only letters or only numbers" onChange={(e) => setPassword(e.target.value)} />
    </Action>
  );
}

export function Verify() {
  const token = useSearchParams()[0].get("token") || "";
  const { refresh } = useApp();
  return <Action title="Confirm your email" button="Confirm email" done="Email confirmed."
    run={async () => { await api.post("/auth/verify", { token }); await refresh(); }} />;
}

export function Unsubscribe() {
  const token = useSearchParams()[0].get("token") || "";
  return <Action title="Stop the daily digest" button="Unsubscribe" done="You will not receive the digest any more."
    run={() => api.post("/auth/unsubscribe", { token })} />;
}

function Paged({ title, url, empty, intro }) {
  const [page, setPage] = useState(1);
  const { saved } = useApp();
  const state = useFetch(url, { page, page_size: 18, v: url.includes("bookmarks") ? saved.length : 0 });
  return (
    <Box sx={{ py: 3 }}>
      <Typography variant="h1" sx={{ mb: 1 }}>{title}</Typography>
      {intro && <Typography color="text.secondary" sx={{ mb: 2 }}>{intro}</Typography>}
      <Async state={state}>
        {(d) => (
          <>
            {d.items.length ? <CardGrid items={d.items} /> : <Empty>{empty}</Empty>}
            {d.total > d.page_size && <Pagination sx={{ my: 3 }} page={page} count={Math.ceil(d.total / d.page_size)} onChange={(_, p) => setPage(p)} />}
          </>
        )}
      </Async>
    </Box>
  );
}

export function Saved() {
  const { user } = useApp();
  if (!user) return <Navigate to="/login" replace />;
  return <Paged title="Saved stories" url="/users/me/bookmarks" empty="Nothing saved yet. Choose “Save” under any story." />;
}

export const Compare = () => (
  <Paged title="Compare coverage" url="/compare" intro="Stories reported by publishers in more than one country."
    empty="No story has been reported from two countries yet. They appear here as more feeds are collected." />
);

export function Coverage() {
  const { id } = useParams();
  const state = useFetch(`/news/${id}/coverage`);
  return (
    <Box sx={{ py: 3 }}>
      <Async state={state}>
        {(d) => (
          <>
            <Typography variant="h1">How it was reported</Typography>
            <Typography color="text.secondary" sx={{ mb: 2 }}>{d.story.title}</Typography>
            <Box sx={{ display: "grid", columnGap: 3, gridTemplateColumns: { xs: "1fr", md: "repeat(auto-fit, minmax(300px, 1fr))" } }}>
              {d.same_story.map((a) => (
                <Box key={a.id}>
                  <ArticleCard a={{ ...a, duplicate_count: 0 }} />
                  <a className="textlink" href={a.url} target="_blank" rel="noreferrer">Read at {a.publisher_name}</a>
                </Box>
              ))}
            </Box>
            {d.same_story.length === 1 && <Empty>Only one publisher has reported this story so far.</Empty>}
            {d.related.length > 0 && (
              <Box sx={{ mt: 4 }}>
                <Typography variant="h2" sx={{ mb: 1 }}>Related reports</Typography>
                <CardGrid items={d.related} />
              </Box>
            )}
          </>
        )}
      </Async>
    </Box>
  );
}
