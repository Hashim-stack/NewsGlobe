import { Alert, Box, Button, Chip, FormControlLabel, Stack, Step, StepLabel, Stepper, Switch, TextField, Typography } from "@mui/material";
import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api, errorText } from "../api";
import { useFetch } from "../components/common";
import { CountryChecklist, CountryDialog } from "../components/CountryPicker";
import { useApp } from "../context";

export function Auth({ mode }) {
  const register = mode === "register";
  const { user, refresh } = useApp();
  const location = useLocation();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to={user.onboarded ? location.state?.from || "/" : "/onboarding"} replace />;
  const field = (name, label, type = "text", helper) => (
    <TextField label={label} type={type} required value={form[name]} helperText={helper} autoComplete={name === "password" ? (register ? "new-password" : "current-password") : name}
      onChange={(e) => setForm({ ...form, [name]: e.target.value })} />
  );
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await api.post(`/auth/${mode}`, register ? form : { email: form.email, password: form.password });
      await refresh();
    } catch (err) { setError(errorText(err)); }
    setBusy(false);
  };
  return (
    <Stack component="form" onSubmit={submit} spacing={2} sx={{ maxWidth: 380, mx: "auto", py: 6 }}>
      <Typography variant="h1">{register ? "Create your account" : "Sign in"}</Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {register && field("name", "Name")}
      {field("email", "Email", "email")}
      {field("password", "Password", "password", register ? "At least 10 characters, not only letters or only numbers" : "")}
      <Button type="submit" variant="contained" disabled={busy}>{register ? "Create account" : "Sign in"}</Button>
      {!register && <Link className="textlink" to="/forgot-password">Forgot your password?</Link>}
      <Link className="textlink" to={register ? "/login" : "/register"}>{register ? "I already have an account" : "Create an account"}</Link>
    </Stack>
  );
}

function CategoryChips({ value, onChange }) {
  const { data } = useFetch("/categories");
  return (
    <Stack direction="row" sx={{ flexWrap: "wrap", gap: 1 }}>
      {(data || []).map((c) => {
        const on = value.includes(c.slug);
        return <Chip key={c.slug} label={c.name} color={on ? "primary" : "default"} variant={on ? "filled" : "outlined"} aria-pressed={on}
          onClick={() => onChange(on ? value.filter((x) => x !== c.slug) : [...value, c.slug])} />;
      })}
    </Stack>
  );
}

export function Onboarding() {
  const { user, countries, categories, saveCountries, savePrefs, fail } = useApp();
  const [step, setStep] = useState(0);
  const [codes, setCodes] = useState(countries.map((c) => c.code));
  const [cats, setCats] = useState(categories);
  const navigate = useNavigate();
  if (!user) return <Navigate to="/login" replace />;
  const next = async () => {
    try {
      if (step === 0) { await saveCountries(codes); setStep(1); }
      else { await savePrefs({ categories: cats, onboarded: true }); navigate("/"); }
    } catch (e) { fail(e); }
  };
  return (
    <Box sx={{ maxWidth: 720, mx: "auto", py: 4 }}>
      <Stepper activeStep={step} sx={{ mb: 3 }}>
        <Step><StepLabel>Countries</StepLabel></Step>
        <Step><StepLabel>Categories</StepLabel></Step>
      </Stepper>
      <Typography variant="h1" sx={{ mb: 2 }}>{step ? "What do you like to read?" : "Which countries do you want news from?"}</Typography>
      {step ? <CategoryChips value={cats} onChange={setCats} /> : <CountryChecklist value={codes} onChange={setCodes} />}
      <Stack direction="row" spacing={2} sx={{ mt: 3 }}>
        {step === 1 && <Button onClick={() => setStep(0)}>Back</Button>}
        <Button variant="contained" onClick={next} disabled={step === 0 && !codes.length}>{step ? "Show my front page" : "Continue"}</Button>
      </Stack>
    </Box>
  );
}

export function Profile() {
  const { user, countries, categories, publishers, savePrefs, notify, fail } = useApp();
  const [editing, setEditing] = useState(false);
  const all = useFetch("/publishers");
  const langs = useFetch("/languages");
  if (!user) return <Navigate to="/login" replace />;
  const save = (patch) => savePrefs(patch).then(() => notify("Preferences saved"), fail);
  const names = [...new Set((all.data || []).map((p) => p.name))];
  return (
    <Box sx={{ maxWidth: 720, py: 4 }}>
      <Typography variant="h1">{user.name}</Typography>
      <Typography color="text.secondary">{user.email}</Typography>
      <Typography variant="h2" sx={{ mt: 4, mb: 1 }}>Countries</Typography>
      <Typography sx={{ mb: 1 }}>{countries.map((c) => c.name).join(", ") || "None selected"}</Typography>
      <Button variant="outlined" onClick={() => setEditing(true)}>Edit countries</Button>
      <Typography variant="h2" sx={{ mt: 4, mb: 1 }}>Categories</Typography>
      <CategoryChips value={categories} onChange={(v) => save({ categories: v })} />
      <Typography variant="h2" sx={{ mt: 4, mb: 1 }}>Preferred publishers</Typography>
      <Stack direction="row" sx={{ flexWrap: "wrap", gap: 1 }}>
        {names.map((n) => {
          const on = publishers.includes(n);
          return <Chip key={n} label={n} color={on ? "primary" : "default"} variant={on ? "filled" : "outlined"} aria-pressed={on}
            onClick={() => save({ publishers: on ? publishers.filter((x) => x !== n) : [...publishers, n] })} />;
        })}
        {!names.length && <Typography color="text.secondary">No publishers are active yet.</Typography>}
      </Stack>
      <Typography variant="h2" sx={{ mt: 4, mb: 1 }}>Languages</Typography>
      <Typography color="text.secondary" sx={{ mb: 1 }}>Choose none to see every language.</Typography>
      <Stack direction="row" sx={{ flexWrap: "wrap", gap: 1 }}>
        {(langs.data || []).map((code) => {
          const on = user.languages.includes(code);
          return <Chip key={code} label={new Intl.DisplayNames(["en"], { type: "language" }).of(code)} color={on ? "primary" : "default"}
            variant={on ? "filled" : "outlined"} aria-pressed={on}
            onClick={() => save({ languages: on ? user.languages.filter((x) => x !== code) : [...user.languages, code] })} />;
        })}
      </Stack>
      <Typography variant="h2" sx={{ mt: 4, mb: 1 }}>Reading options</Typography>
      <Stack>
        <FormControlLabel label="International discovery: also recommend news outside my countries"
          control={<Switch checked={user.intl_discovery} onChange={(e) => save({ intl_discovery: e.target.checked })} />} />
        <FormControlLabel label={user.email_verified ? "Daily email digest of my top stories" : "Daily email digest (confirm your email first)"}
          control={<Switch checked={user.digest} disabled={!user.email_verified} onChange={(e) => save({ digest: e.target.checked })} />} />
        <FormControlLabel label="Newspaper layout" control={<Switch checked={user.newspaper_view} onChange={(e) => save({ newspaper_view: e.target.checked })} />} />
      </Stack>
      <CountryDialog open={editing} onClose={() => setEditing(false)} />
    </Box>
  );
}
