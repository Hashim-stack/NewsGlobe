import { Autocomplete, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, MenuItem, Stack, Switch, TextField, Typography } from "@mui/material";
import { useEffect, useState } from "react";
import { api, fmtDate, fmtTime } from "../api";
import { Async, Flag, useFetch } from "../components/common";
import { useApp } from "../context";
import { DataTable, SimpleTable, Title, useAction, useConfirm } from "./shared";

const options = (list) => list.map((s) => [s, s]);
const Row = ({ children }) => <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap" }}>{children}</Box>;

// ---- users
export function Users() {
  const { user: me } = useApp();
  const { run, version } = useAction();
  const confirm = useConfirm();
  const [open, setOpen] = useState(null);
  const change = (u, field, value) => confirm({ title: `Change ${field} for ${u.email}?`, body: `${field} changes from ${u[field]} to ${value}. Their current sessions end.`,
    action: "Change", danger: true, run: () => run(api.patch(`/admin/users/${u.id}/${field}`, { [field]: value }), `User ${field} updated`) });
  const select = (u, field, values) => (
    <TextField select size="small" variant="standard" value={u[field]} disabled={u.id === me.id} aria-label={field} onChange={(e) => change(u, field, e.target.value)}>
      {values.map((v) => <MenuItem key={v} value={v}>{v}</MenuItem>)}
    </TextField>
  );
  return (
    <>
      <Title>Users</Title>
      <DataTable url="/admin/users" search="Search name or email" version={version} sortable
        filters={[{ name: "role", label: "Role", options: options(["user", "admin"]) }, { name: "status", label: "Status", options: options(["active", "inactive", "suspended"]) }]}
        columns={[{ label: "Name", sort: "name", render: (u) => u.name }, { label: "Email", sort: "email", render: (u) => u.email },
          { label: "Role", sort: "role", render: (u) => select(u, "role", ["user", "admin"]) },
          { label: "Status", sort: "status", render: (u) => select(u, "status", ["active", "inactive", "suspended"]) },
          { label: "Registered", sort: "created_at", render: (u) => fmtDate(u.created_at) },
          { label: "Last active", sort: "last_active_at", render: (u) => fmtTime(u.last_active_at) },
          { label: "", render: (u) => <Button size="small" onClick={() => setOpen(u.id)}>View</Button> }]} />
      {open && <UserDialog id={open} onClose={() => setOpen(null)} />}
    </>
  );
}

function UserDialog({ id, onClose }) {
  const state = useFetch(`/admin/users/${id}`);
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>User details</DialogTitle>
      <DialogContent>
        <Async state={state}>
          {(d) => (
            <>
              <Typography>{d.user.name}, {d.user.email}. {d.user.role}, {d.user.status}. Registered {fmtDate(d.user.created_at)}.</Typography>
              <Typography sx={{ mt: 1 }}>Countries: {d.countries.map((c) => c.name).join(", ") || "none"}</Typography>
              <Typography>Categories: {d.categories.join(", ") || "none"}</Typography>
              <Typography>Preferred publishers: {d.publishers.join(", ") || "none"}</Typography>
              <Typography variant="h3" sx={{ my: 1.5 }}>Reading history and clicks</Typography>
              <SimpleTable rows={d.history} empty="This user has not opened any articles." columns={[
                { label: "When", render: (h) => fmtTime(h.created_at) }, { label: "Activity", render: (h) => h.event },
                { label: "Article", render: (h) => h.title }, { label: "Seconds", render: (h) => (h.event === "read" ? h.duration_seconds : "") }]} />
            </>
          )}
        </Async>
      </DialogContent>
      <DialogActions><Button onClick={onClose}>Close</Button></DialogActions>
    </Dialog>
  );
}

// ---- articles
export function ArticleDialog({ id, onClose, run }) {
  const state = useFetch(`/admin/articles/${id}`);
  const cats = useFetch("/categories");
  const countries = useFetch("/countries");
  const [form, setForm] = useState(null);
  useEffect(() => {
    const a = state.data;
    if (a) setForm({ title: a.title, summary: a.summary, language: a.language, category_id: a.category_id ?? "",
      moderation_status: a.moderation_status, news_countries: a.news_countries.map((c) => c.code), duplicate_of: a.duplicate_of ?? "" });
  }, [state.data]);
  const save = async () => {
    const a = state.data;
    const patch = {};
    for (const key of ["title", "summary", "language", "moderation_status"]) if (form[key] !== a[key]) patch[key] = form[key];
    if (form.category_id !== "" && form.category_id !== a.category_id) patch.category_id = form.category_id;
    if (form.news_countries.join() !== a.news_countries.map((c) => c.code).join()) patch.news_countries = form.news_countries;
    const dup = form.duplicate_of === "" ? null : Number(form.duplicate_of);
    if (dup !== a.duplicate_of) patch.duplicate_of = dup;
    if (!Object.keys(patch).length) return onClose();
    if (await run(api.patch(`/admin/articles/${id}`, patch), "Article updated") !== null) onClose();
  };
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>Article {id}</DialogTitle>
      <DialogContent>
        <Async state={state}>
          {(a) => form && (
            <Stack spacing={2} sx={{ pt: 1 }}>
              <Typography variant="body2">
                Publisher: {a.publisher_name} ({a.source_country}). Original link: <a className="textlink" href={a.url} target="_blank" rel="noreferrer">{a.url}</a>
              </Typography>
              <TextField label="Title" value={form.title} onChange={set("title")} />
              <TextField label="Summary" multiline minRows={3} value={form.summary} onChange={set("summary")} />
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField select fullWidth label="Category" value={form.category_id} onChange={set("category_id")}>
                  {(cats.data || []).map((c) => <MenuItem key={c.id} value={c.id}>{c.name}</MenuItem>)}
                </TextField>
                <TextField select fullWidth label="Review state" value={form.moderation_status} onChange={set("moderation_status")}>
                  {["published", "reviewed", "hidden", "invalid"].map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
                </TextField>
                <TextField fullWidth label="Language code" value={form.language} onChange={set("language")} />
              </Stack>
              <Autocomplete multiple options={(countries.data || []).map((c) => c.code)} value={form.news_countries}
                getOptionLabel={(code) => countries.data?.find((c) => c.code === code)?.name || code}
                onChange={(_, v) => setForm({ ...form, news_countries: v })}
                renderInput={(p) => <TextField {...p} label="Countries the story is about (first is primary)" />} />
              <TextField label="Duplicate of article ID (empty if original)" type="number" value={form.duplicate_of} onChange={set("duplicate_of")} />
              {a.duplicates.length > 0 && <Typography variant="body2">Duplicates of this article: {a.duplicates.map((d) => `#${d.id} ${d.publisher_name}`).join(", ")}</Typography>}
            </Stack>
          )}
        </Async>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={save} disabled={!form}>Save changes</Button>
      </DialogActions>
    </Dialog>
  );
}

export function Articles() {
  const { run, version } = useAction();
  const confirm = useConfirm();
  const [editing, setEditing] = useState(null);
  const cats = useFetch("/categories");
  const countries = useFetch("/countries");
  const sources = useFetch("/admin/sources", { page_size: 100 });
  return (
    <>
      <Title>Articles</Title>
      <DataTable url="/admin/articles" search="Search titles" version={version} filters={[
        { name: "country", label: "Story country", options: (countries.data || []).filter((c) => c.article_count).map((c) => [c.code, c.name]) },
        { name: "category", label: "Category", options: (cats.data || []).map((c) => [c.slug, c.name]) },
        { name: "source_id", label: "Source", options: (sources.data?.items || []).map((s) => [s.id, s.name]) },
        { name: "processing_status", label: "Processing", options: options(["pending", "processed", "unclassified", "failed", "duplicate"]) },
        { name: "moderation_status", label: "Review state", options: [["waiting", "Waiting for review"], ...options(["published", "reviewed", "hidden", "invalid"])] },
        { name: "date_from", label: "From", type: "date" }, { name: "date_to", label: "To", type: "date" }]}
        columns={[{ label: "Title", render: (a) => <Box sx={{ minWidth: 260 }}>{a.title}</Box> },
          { label: "Publisher", render: (a) => <><Flag code={countries.data?.find((c) => c.name === a.source_country)?.code || "xx"} size={10} /> {a.publisher_name}</> },
          { label: "About", render: (a) => a.news_countries.map((c) => c.name).join(", ") },
          { label: "Category", render: (a) => a.category || "None" }, { label: "Processing", render: (a) => a.processing_status },
          { label: "Review", render: (a) => (a.publishes_at ? `Waiting. Goes live at ${new Date(a.publishes_at).toLocaleTimeString(undefined, { timeStyle: "short" })}` : a.moderation_status) }, { label: "Published", render: (a) => fmtDate(a.published_at) },
          { label: "", render: (a) => (
            <Row>
              <Button size="small" onClick={() => setEditing(a.id)}>Edit</Button>
              {a.moderation_status !== "reviewed" && <Button size="small" onClick={() => run(api.patch(`/admin/articles/${a.id}`, { moderation_status: "reviewed" }), "Marked reviewed")}>Approve</Button>}
              <Button size="small" onClick={() => run(api.patch(`/admin/articles/${a.id}`, { moderation_status: a.moderation_status === "hidden" ? "published" : "hidden" }), "Visibility updated")}>
                {a.moderation_status === "hidden" ? "Unhide" : "Hide"}</Button>
              <Button size="small" color="error" onClick={() => confirm({ title: "Delete this article?", body: `“${a.title}” is removed from the site and will not be collected again.`,
                action: "Delete article", danger: true, run: () => run(api.delete(`/admin/articles/${a.id}`), "Article deleted") })}>Delete</Button>
            </Row>
          ) }]} />
      {editing && <ArticleDialog id={editing} onClose={() => setEditing(null)} run={run} />}
    </>
  );
}

// ---- sources
const BLANK = { name: "", rss_url: "", website_url: "", country: "", language: "en", category_id: "", is_active: false, is_domestic: false };

function SourceDialog({ source, onClose, run }) {
  const cats = useFetch("/categories");
  const countries = useFetch("/countries");
  const [form, setForm] = useState(source ? Object.fromEntries(Object.keys(BLANK).map((k) => [k, source[k] ?? ""])) : BLANK);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    const body = { ...form, category_id: form.category_id || null };
    const ok = await run(source ? api.patch(`/admin/sources/${source.id}`, body) : api.post("/admin/sources", body), source ? "Source updated" : "Source added");
    setBusy(false);
    if (ok !== null) onClose();
  };
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <Box component="form" onSubmit={save}>
        <DialogTitle>{source ? "Edit source" : "Add source"}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <TextField required label="Source name" value={form.name} onChange={set("name")} />
            <TextField required type="url" label="RSS feed URL" value={form.rss_url} onChange={set("rss_url")} />
            <TextField required type="url" label="Website URL" value={form.website_url} onChange={set("website_url")} />
            <Autocomplete options={countries.data || []} getOptionLabel={(c) => c.name} value={(countries.data || []).find((c) => c.code === form.country) || null}
              onChange={(_, c) => setForm({ ...form, country: c?.code || "" })} renderInput={(p) => <TextField {...p} required label="Publisher's country" />} />
            <Stack direction="row" spacing={2}>
              <TextField required label="Language code" value={form.language} onChange={set("language")} sx={{ width: 140 }} />
              <TextField select fullWidth label="Feed category" value={form.category_id} onChange={set("category_id")} helperText="Leave empty to let the classifier decide">
                <MenuItem value="">Mixed</MenuItem>
                {(cats.data || []).map((c) => <MenuItem key={c.id} value={c.id}>{c.name}</MenuItem>)}
              </TextField>
            </Stack>
            <FormControlLabel label="Domestic feed: stories naming no country are about the publisher's country"
              control={<Switch checked={form.is_domestic} onChange={(e) => setForm({ ...form, is_domestic: e.target.checked })} />} />
            <FormControlLabel label="Active (the feed is validated before activation)"
              control={<Switch checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="contained" disabled={busy}>{source ? "Save source" : "Add source"}</Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}

export function Sources() {
  const { run, version } = useAction();
  const { notify, fail } = useApp();
  const confirm = useConfirm();
  const [editing, setEditing] = useState(undefined);
  const test = async (s) => {
    notify(`Testing ${s.name}…`, "info");
    try {
      const { data } = await api.post(`/admin/sources/${s.id}/test`);
      notify(data.ok ? `${s.name} works: ${data.items} entries` : `${s.name} failed: ${data.error}`, data.ok ? "success" : "error");
    } catch (e) { fail(e); }
  };
  return (
    <>
      <Title actions={<Button variant="contained" onClick={() => setEditing(null)}>Add source</Button>}>News sources</Title>
      <DataTable url="/admin/sources" search="Search name or URL" version={version}
        filters={[{ name: "active", label: "Active", options: [["true", "Active"], ["false", "Inactive"]] }]}
        columns={[{ label: "Source", render: (s) => <Box sx={{ maxWidth: 320, wordBreak: "break-all" }}><strong>{s.name}</strong><br />
            <Typography variant="caption">{s.rss_url}</Typography></Box> },
          { label: "Country", render: (s) => <><Flag code={s.country} size={10} /> {s.country_name}</> },
          { label: "Language", render: (s) => s.language }, { label: "Category", render: (s) => s.category || "Mixed" },
          { label: "Articles", render: (s) => s.article_count },
          { label: "Availability", render: (s) => (s.availability == null ? "Not fetched" : `${s.availability}%`) },
          { label: "Last success", render: (s) => fmtTime(s.last_success_at) },
          { label: "Latest error", render: (s) => <Box sx={{ maxWidth: 220, color: "error.main", wordBreak: "break-word" }}>{s.last_error}</Box> },
          { label: "Active", render: (s) => <Switch size="small" checked={s.is_active} slotProps={{ input: { "aria-label": `Activate ${s.name}` } }}
              onChange={(e) => run(api.patch(`/admin/sources/${s.id}`, { is_active: e.target.checked }), e.target.checked ? "Source validated and activated" : "Source disabled")} /> },
          { label: "", render: (s) => (
            <Row>
              <Button size="small" onClick={() => test(s)}>Test</Button>
              <Button size="small" disabled={!s.is_active} onClick={() => run(api.post(`/admin/sources/${s.id}/collect`), "Collection queued")}>Collect now</Button>
              <Button size="small" onClick={() => setEditing(s)}>Edit</Button>
              <Button size="small" color="error" onClick={() => confirm({ title: `Remove ${s.name}?`, body: "Collection stops. Articles already collected are kept.",
                action: "Remove source", danger: true, run: () => run(api.delete(`/admin/sources/${s.id}`), "Source removed") })}>Remove</Button>
            </Row>
          ) }]} />
      {editing !== undefined && <SourceDialog source={editing} onClose={() => setEditing(undefined)} run={run} />}
    </>
  );
}

// ---- countries
export function Countries() {
  const { run, version } = useAction();
  const confirm = useConfirm();
  const toggle = (c) => {
    const go = () => run(api.patch(`/admin/countries/${c.id}`, { is_active: !c.is_active }), `${c.name} ${c.is_active ? "deactivated" : "activated"}`);
    if (!c.is_active) return go();
    confirm({ title: `Deactivate ${c.name}?`, body: `Users can no longer select it and its sources stop collecting. ${c.followers} users follow it.`, action: "Deactivate", danger: true, run: go });
  };
  return (
    <>
      <Title>Countries</Title>
      <Typography sx={{ mb: 2 }} color="text.secondary">“Published from” counts articles by publisher country. “Stories about” counts articles by the country they concern.</Typography>
      <DataTable url="/admin/countries" search="Search name or code" version={version}
        filters={[{ name: "with_sources", label: "Sources", options: [["true", "Has sources"]] }]}
        columns={[{ label: "Country", render: (c) => <><Flag code={c.iso2_code} size={11} /> {c.name}</> },
          { label: "ISO", render: (c) => `${c.iso2_code} / ${c.iso3_code}` },
          { label: "Sources (active)", render: (c) => `${c.sources} (${c.active_sources})` },
          { label: "Collection", render: (c) => !c.active_sources ? "No active source" : c.failing_sources ? `${c.failing_sources} failing` : c.last_success_at ? `Last success ${fmtTime(c.last_success_at)}` : "Not collected yet" },
          { label: "Published from", render: (c) => c.published_from }, { label: "Stories about", render: (c) => c.stories_about },
          { label: "Followers", render: (c) => c.followers },
          { label: "Available", render: (c) => <Switch size="small" checked={c.is_active} onChange={() => toggle(c)} slotProps={{ input: { "aria-label": `Availability of ${c.name}` } }} /> }]} />
    </>
  );
}

// ---- audit and settings
export function Audit() {
  return (
    <>
      <Title>Audit logs</Title>
      <DataTable url="/admin/audit-logs" search="Search action, admin or record"
        columns={[{ label: "When", render: (l) => fmtTime(l.created_at) }, { label: "Administrator", render: (l) => `${l.admin_email || "deleted"} (ID ${l.admin_id ?? "none"})` },
          { label: "Action", render: (l) => l.action }, { label: "Record", render: (l) => (l.entity_type ? `${l.entity_type} ${l.entity_id ?? ""}` : "") },
          { label: "Details", render: (l) => <Box sx={{ maxWidth: 420, wordBreak: "break-word", fontSize: 12 }}>{JSON.stringify(l.details)}</Box> }]} />
    </>
  );
}

const SETTINGS = {
  duplicate_threshold: ["Duplicate threshold", "Cosine similarity (0.2 to 0.95) at which a story counts as a duplicate", 0.01],
  duplicate_window_hours: ["Duplicate window (hours)", "How far apart two publications may be and still be compared", 1],
  collect_interval_minutes: ["Collection interval (minutes)", "0 turns scheduled collection off", 1],
  classification_min_confidence: ["Minimum CNN confidence", "Below this an article is left unclassified for review", 0.01],
  max_items_per_feed: ["Entries read per feed", "1 to 200", 1],
  review_window_minutes: ["Review window (minutes)", "New stories go live after this long unless you hide or delete them. 0 publishes at once.", 1],
  digest_hour_utc: ["Digest send hour (UTC)", "0 to 23. 2 is 7:30 in India.", 1],
  retention_days: ["Keep news for (days)", "Older news is deleted automatically. Saved articles are kept. 0 keeps everything.", 1],
};

export function Settings() {
  const state = useFetch("/admin/settings");
  const { run } = useAction();
  const [form, setForm] = useState(null);
  useEffect(() => { if (state.data) setForm(state.data); }, [state.data]);
  const save = (e) => {
    e.preventDefault();
    run(api.put("/admin/settings", Object.fromEntries(Object.keys(SETTINGS).map((k) => [k, Number(form[k])]))), "Settings saved");
  };
  return (
    <>
      <Title>Settings</Title>
      <Async state={state}>
        {() => form && (
          <Stack component="form" onSubmit={save} spacing={2.5} sx={{ maxWidth: 460 }}>
            {Object.entries(SETTINGS).map(([k, [label, help, step]]) => (
              <TextField key={k} type="number" label={label} helperText={help} value={form[k]} slotProps={{ htmlInput: { step } }} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
            ))}
            <Box><Button type="submit" variant="contained">Save settings</Button></Box>
            <Typography variant="body2" color="text.secondary">Database credentials and signing secrets are set through environment variables and are never shown here.</Typography>
          </Stack>
        )}
      </Async>
    </>
  );
}
