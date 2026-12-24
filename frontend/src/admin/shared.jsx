import { Box, Button, Dialog, DialogActions, DialogContent, DialogContentText, DialogTitle, MenuItem, Table, TableBody, TableCell, TableContainer, TableHead, TablePagination, TableRow, TableSortLabel, TextField, Typography } from "@mui/material";
import { createContext, useContext, useEffect, useState } from "react";
import { Empty, Failed, Loading, useFetch } from "../components/common";
import { useApp } from "../context";

export const Title = ({ children, actions }) => (
  <Box sx={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 1.5, mb: 2 }}>
    <Typography variant="h1" sx={{ flex: 1, fontSize: "1.9rem" }}>{children}</Typography>
    {actions}
  </Box>
);
export const Section = ({ title, children }) => (
  <Box component="section" sx={{ borderTop: 2, borderColor: "text.primary", pt: 1, mb: 3, minWidth: 0 }}>
    <Typography variant="h3" component="h2" sx={{ mb: 1 }}>{title}</Typography>
    {children}
  </Box>
);
export const Columns = ({ children, min = 380 }) => (
  <Box sx={{ display: "grid", gap: 3, gridTemplateColumns: `repeat(auto-fit, minmax(min(100%, ${min}px), 1fr))` }}>{children}</Box>
);
export const Stats = ({ items }) => (
  <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", mb: 3, borderTop: 1, borderColor: "divider" }}>
    {items.map(([label, value]) => (
      <Box key={label} sx={{ py: 1.5, pr: 2, borderBottom: 1, borderColor: "divider" }}>
        <Typography variant="h2" component="p">{value ?? "No data"}</Typography>
        <Typography variant="body2" color="text.secondary">{label}</Typography>
      </Box>
    ))}
  </Box>
);

export function SimpleTable({ columns, rows, empty = "Nothing recorded yet.", rowKey = (r, i) => r.id ?? i, sort, onSort }) {
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    <TableContainer sx={{ bgcolor: "background.paper", border: 1, borderColor: "divider" }}>
      <Table size="small">
        <TableHead>
          <TableRow>{columns.map((c) => (
            <TableCell key={c.label} sx={{ fontWeight: 700 }}>
              {c.sort && onSort ? <TableSortLabel active={sort?.sort === c.sort} direction={sort?.sort === c.sort ? sort.order : "asc"} onClick={() => onSort(c.sort)}>{c.label}</TableSortLabel> : c.label}
            </TableCell>
          ))}</TableRow>
        </TableHead>
        <TableBody>
          {rows.map((r, i) => <TableRow key={rowKey(r, i)} hover>{columns.map((c) => <TableCell key={c.label}>{c.render(r)}</TableCell>)}</TableRow>)}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

/** Server-paginated table with search and select filters. */
export function DataTable({ url, columns, filters = [], search, version = 0, sortable }) {
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(20);
  const [values, setValues] = useState({});
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [sort, setSort] = useState(sortable ? { sort: "created_at", order: "desc" } : null);
  useEffect(() => { const t = setTimeout(() => { setDebounced(q); setPage(0); }, 300); return () => clearTimeout(t); }, [q]);
  const clean = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== ""));
  const state = useFetch(url, { ...clean, ...sort, ...(debounced && { q: debounced }), page: page + 1, page_size: size, v: version });
  const [last, setLast] = useState(null);
  useEffect(() => { if (state.data) setLast(state.data); }, [state.data]);
  const data = state.data || last;
  const set = (name, v) => { setValues({ ...values, [name]: v }); setPage(0); };
  const onSort = (key) => setSort({ sort: key, order: sort.sort === key && sort.order === "asc" ? "desc" : "asc" });
  return (
    <Box>
      <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1.5, mb: 1.5 }}>
        {search && <TextField size="small" label={search} value={q} onChange={(e) => setQ(e.target.value)} />}
        {filters.map((f) => f.type === "date" ? (
          <TextField key={f.name} size="small" type="date" label={f.label} value={values[f.name] || ""} onChange={(e) => set(f.name, e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
        ) : (
          <TextField key={f.name} select size="small" label={f.label} value={values[f.name] ?? ""} sx={{ minWidth: 170 }} onChange={(e) => set(f.name, e.target.value)}>
            <MenuItem value="">All</MenuItem>
            {f.options.map(([v, label]) => <MenuItem key={v} value={v}>{label}</MenuItem>)}
          </TextField>
        ))}
      </Box>
      {state.error ? <Failed error={state.error} retry={state.reload} /> : !data ? <Loading /> : (
        <>
          <SimpleTable columns={columns} rows={data.items} empty="No records match." sort={sort} onSort={sortable && onSort} />
          <TablePagination component="div" count={data.total} page={page} rowsPerPage={size} rowsPerPageOptions={[10, 20, 50, 100]}
            onPageChange={(_, p) => setPage(p)} onRowsPerPageChange={(e) => { setSize(+e.target.value); setPage(0); }} />
        </>
      )}
    </Box>
  );
}

const Confirm = createContext(null);
export const useConfirm = () => useContext(Confirm);
export function ConfirmProvider({ children }) {
  const [ask, setAsk] = useState(null);
  const close = () => setAsk(null);
  return (
    <Confirm.Provider value={setAsk}>
      {children}
      <Dialog open={!!ask} onClose={close}>
        <DialogTitle>{ask?.title}</DialogTitle>
        <DialogContent><DialogContentText>{ask?.body}</DialogContentText></DialogContent>
        <DialogActions>
          <Button onClick={close}>Cancel</Button>
          <Button variant="contained" color={ask?.danger ? "error" : "primary"} onClick={() => { ask.run(); close(); }}>{ask?.action}</Button>
        </DialogActions>
      </Dialog>
    </Confirm.Provider>
  );
}

/** Runs an API call, shows a toast, and bumps `version` so tables reload. */
export function useAction() {
  const { notify, fail } = useApp();
  const [version, setVersion] = useState(0);
  const run = async (request, message) => {
    try {
      const r = await request;
      notify(message);
      setVersion((v) => v + 1);
      return r;
    } catch (e) { fail(e); return null; }
  };
  return { version, run };
}
