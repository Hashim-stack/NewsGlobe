import { Box, MenuItem, Pagination, Stack, TextField, ToggleButton, ToggleButtonGroup } from "@mui/material";
import { useEffect, useState } from "react";
import { useApp } from "../context";
import { Broadsheet, CardGrid } from "./articles";
import { Async, Empty, useFetch } from "./common";

export function ViewToggle() {
  const { user, savePrefs, fail } = useApp();
  if (!user) return null;
  return (
    <ToggleButtonGroup size="small" exclusive value={user.newspaper_view ? "paper" : "cards"} aria-label="Page layout"
      onChange={(_, v) => v && savePrefs({ newspaper_view: v === "paper" }).catch(fail)}>
      <ToggleButton value="cards">Standard</ToggleButton>
      <ToggleButton value="paper">Newspaper</ToggleButton>
    </ToggleButtonGroup>
  );
}

/** Paginated, filterable article list for any news endpoint. */
export default function Listing({ url, params = {}, title, header, showCategory = true }) {
  const { user, countries } = useApp();
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState("newest");
  const resetKey = url + JSON.stringify(params);
  useEffect(() => setPage(1), [resetKey]);
  const all = useFetch("/categories");
  const state = useFetch(url, { ...params, ...(category && { category }), ...(url !== "/recommendations" && { sort }), page, page_size: 18 });
  return (
    <Box>
      <Stack direction="row" sx={{ flexWrap: "wrap", gap: 1.5, my: 2, alignItems: "center", justifyContent: "flex-end" }}>
        {showCategory && (
          <TextField select size="small" label="Category" value={category} sx={{ width: 180 }} onChange={(e) => { setCategory(e.target.value); setPage(1); }}>
            <MenuItem value="">All categories</MenuItem>
            {(all.data || []).map((c) => <MenuItem key={c.slug} value={c.slug}>{c.name}</MenuItem>)}
          </TextField>
        )}
        {url !== "/recommendations" && (
          <TextField select size="small" label="Sort by date" value={sort} sx={{ width: 160 }} onChange={(e) => { setSort(e.target.value); setPage(1); }}>
            <MenuItem value="newest">Newest first</MenuItem>
            <MenuItem value="oldest">Oldest first</MenuItem>
          </TextField>
        )}
        <ViewToggle />
      </Stack>
      <Async state={state}>
        {(data) => (
          <>
            {header?.(data)}
            {!data.items.length ? <Empty>{data.message || "No articles match. Try another category or check back after the next collection."}</Empty>
              : user?.newspaper_view ? <Broadsheet countries={countries} sections={[{ key: "list", title, articles: data.items }]} />
                : <CardGrid items={data.items} />}
            {data.total > data.page_size && (
              <Pagination sx={{ my: 3 }} page={page} count={Math.ceil(data.total / data.page_size)} onChange={(_, p) => { setPage(p); window.scrollTo(0, 0); }} />
            )}
          </>
        )}
      </Async>
    </Box>
  );
}
