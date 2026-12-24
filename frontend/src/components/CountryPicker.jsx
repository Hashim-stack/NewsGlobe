import { Box, Button, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Stack, TextField, Typography } from "@mui/material";
import { useState } from "react";
import { useApp } from "../context";
import { Async, Flag, useFetch } from "./common";

/** Searchable multi-select of every supported country. `value` is a list of ISO-2 codes. */
export function CountryChecklist({ value, onChange, height = 340 }) {
  const [q, setQ] = useState("");
  const state = useFetch("/countries");
  const toggle = (code) => onChange(value.includes(code) ? value.filter((c) => c !== code) : [...value, code]);
  return (
    <Async state={state}>
      {(all) => {
        const needle = q.trim().toLowerCase();
        const shown = all.filter((c) => !needle || c.name.toLowerCase().includes(needle) || c.code.toLowerCase() === needle || c.code3.toLowerCase() === needle)
          .sort((a, b) => (b.source_count > 0) - (a.source_count > 0) || a.name.localeCompare(b.name));
        return (
          <Box>
            <TextField fullWidth size="small" label="Search countries" value={q} onChange={(e) => setQ(e.target.value)} />
            <Stack direction="row" sx={{ flexWrap: "wrap", gap: 0.75, my: 1.5, minHeight: 32 }}>
              {value.map((code) => {
                const c = all.find((x) => x.code === code);
                return c && <Chip key={code} icon={<Flag code={code} size={12} />} label={c.name} onDelete={() => toggle(code)} sx={{ pl: 0.5 }} />;
              })}
              {!value.length && <Typography variant="body2" color="text.secondary">No countries selected yet.</Typography>}
            </Stack>
            <Box sx={{ height, overflowY: "auto", border: 1, borderColor: "divider", display: "grid", gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" }, alignContent: "start" }}>
              {shown.map((c) => (
                <Box component="label" key={c.code} sx={{ display: "flex", alignItems: "center", gap: 1, px: 1, cursor: "pointer", "&:hover": { bgcolor: "action.hover" } }}>
                  <Checkbox size="small" checked={value.includes(c.code)} onChange={() => toggle(c.code)} />
                  <Flag code={c.code} />
                  <Typography variant="body2" sx={{ flex: 1 }}>{c.name}</Typography>
                  {c.source_count > 0 && <Typography variant="caption" color="text.secondary">{c.source_count} local {c.source_count === 1 ? "source" : "sources"}</Typography>}
                </Box>
              ))}
              {!shown.length && <Typography sx={{ p: 2 }} color="text.secondary">No country matches “{q}”.</Typography>}
            </Box>
          </Box>
        );
      }}
    </Async>
  );
}

export function CountryDialog({ open, onClose }) {
  return open ? <Editor onClose={onClose} /> : null;
}

function Editor({ onClose }) {
  const { countries, saveCountries, notify, fail } = useApp();
  const [value, setValue] = useState(countries.map((c) => c.code));
  const save = () => saveCountries(value).then(() => { notify("Countries saved"); onClose(); }, fail);
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Your countries</DialogTitle>
      <DialogContent><Box sx={{ pt: 1 }}><CountryChecklist value={value} onChange={setValue} /></Box></DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={save}>Save countries</Button>
      </DialogActions>
    </Dialog>
  );
}
