import { Alert, Box, Button, Stack, TextField, Typography } from "@mui/material";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Async, Failed, Flag, Loading, useFetch } from "../components/common";
import Listing from "../components/Listing";
import { useApp } from "../context";

function useToggleCountry() {
  const { user, countries, saveCountries, notify, fail } = useApp();
  const navigate = useNavigate();
  const has = (code) => countries.some((c) => c.code === code);
  const toggle = (c) => {
    if (!user) return navigate("/login");
    const codes = countries.map((x) => x.code);
    saveCountries(has(c.code) ? codes.filter((x) => x !== c.code) : [...codes, c.code])
      .then(() => notify(`${c.name} ${has(c.code) ? "removed from" : "added to"} your countries`), fail);
  };
  return { has, toggle };
}

export default function Countries() {
  const [q, setQ] = useState("");
  const [only, setOnly] = useState(false);
  const state = useFetch("/countries", { q });
  const { has, toggle } = useToggleCountry();
  return (
    <Box sx={{ py: 3 }}>
      <Typography variant="h1" sx={{ mb: 2 }}>Countries</Typography>
      <Stack direction="row" sx={{ gap: 2, flexWrap: "wrap", mb: 2 }}>
        <TextField size="small" label="Search countries" value={q} onChange={(e) => setQ(e.target.value)} />
        <Button variant={only ? "contained" : "outlined"} onClick={() => setOnly(!only)}>With news or sources only</Button>
      </Stack>
      <Async state={state}>
        {(list) => (
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr", md: "1fr 1fr 1fr" }, columnGap: 3 }}>
            {list.filter((c) => !only || c.source_count || c.article_count).map((c) => (
              <Stack key={c.code} direction="row" sx={{ alignItems: "center", gap: 1.5, py: 1, borderTop: 1, borderColor: "divider" }}>
                <Flag code={c.code} size={20} />
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Link to={`/country/${c.slug}`}><Typography variant="h4" component="h3">{c.name}</Typography></Link>
                  <Typography variant="caption" color="text.secondary">
                    {c.article_count} {c.article_count === 1 ? "story" : "stories"}, {c.source_count} local {c.source_count === 1 ? "source" : "sources"}
                  </Typography>
                </Box>
                <Button size="small" variant={has(c.code) ? "contained" : "outlined"} aria-pressed={has(c.code)} onClick={() => toggle(c)}>
                  {has(c.code) ? "Following" : "Follow"}
                </Button>
              </Stack>
            ))}
            {!list.length && <Typography color="text.secondary">No country matches that search.</Typography>}
          </Box>
        )}
      </Async>
    </Box>
  );
}

export function CountryPage() {
  const { slug } = useParams();
  const info = useFetch(`/news/country/${slug}`, { page_size: 1 });
  const { has, toggle } = useToggleCountry();
  if (info.error) return <Failed error={info.error} retry={info.reload} />;
  if (!info.data) return <Loading />;
  const c = info.data.country;
  return (
    <Box sx={{ py: 3 }}>
      <Stack direction="row" sx={{ alignItems: "center", gap: 2, flexWrap: "wrap" }}>
        <Flag code={c.code} size={28} />
        <Typography variant="h1" sx={{ flex: 1 }}>{c.name} News</Typography>
        <Button variant={has(c.code) ? "outlined" : "contained"} onClick={() => toggle(c)}>
          {has(c.code) ? "Remove from my countries" : "Add to my countries"}
        </Button>
      </Stack>
      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
        {info.data.sources.length ? <>Publishers based here: {info.data.sources.map((s, i) => (
          <span key={s.name + i}>{i > 0 && ", "}<a className="textlink" href={s.website_url} target="_blank" rel="noreferrer">{s.name}</a>{!s.healthy && " (feed currently unavailable)"}</span>
        ))}</> : "No active publisher is based here. Stories come from publishers elsewhere."}
      </Typography>
      <Listing key={slug} url={`/news/country/${slug}`} title={`${c.name} News`}
        header={(d) => d.fallback && <Alert severity="info" sx={{ mb: 2 }}>{d.message}</Alert>} />
    </Box>
  );
}
