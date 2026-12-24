import { Alert, Box, Button, Stack, Tab, Tabs, Typography } from "@mui/material";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ArticleCard, Broadsheet, CardGrid } from "../components/articles";
import { Async, Empty, Flag, useFetch } from "../components/common";
import { CountryDialog } from "../components/CountryPicker";
import Listing, { ViewToggle } from "../components/Listing";
import { useApp } from "../context";

const Heading = ({ children, country }) => (
  <Box sx={{ borderTop: 2, borderColor: "text.primary", pt: 1, mt: 4, mb: 1, display: "flex", gap: 1.25, alignItems: "center" }}>
    {country && <Flag code={country.code} />}
    <Typography variant="h2">{children}</Typography>
  </Box>
);

function Recommended() {
  const state = useFetch("/recommendations", { page_size: 6 });
  return (
    <Async state={state}>
      {(d) => d.items.length ? d.items.map((a) => <ArticleCard key={a.id} a={a} variant="compact" fromRec />)
        : <Empty>Recommendations appear once there are stories about your countries.</Empty>}
    </Async>
  );
}

function FrontPage({ version }) {
  const { user, countries } = useApp();
  const state = useFetch("/news/home", { v: version });
  return (
    <Async state={state}>
      {({ sections }) => {
        if (user.newspaper_view) return <Broadsheet sections={sections} countries={countries} />;
        const [top, ...rest] = sections;
        return (
          <>
            <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "2fr 1fr" }, columnGap: 4 }}>
              <Box>
                <Heading>{top.title}</Heading>
                {top.articles.length ? (
                  <>
                    <ArticleCard a={top.articles[0]} variant="lead" />
                    <CardGrid items={top.articles.slice(1)} columns={2} />
                  </>
                ) : <Empty>No stories about your countries have been collected yet.</Empty>}
              </Box>
              <Box component="aside">
                <Heading>Recommended for you</Heading>
                <Recommended />
              </Box>
            </Box>
            {rest.map((s) => (
              <section key={s.key}>
                <Heading country={s.country}>{s.title}</Heading>
                {s.message && <Alert severity="info" sx={{ mb: 1 }}>{s.message}</Alert>}
                {s.articles.length ? <CardGrid items={s.articles} /> : !s.message && <Empty>No stories here yet.</Empty>}
                {s.country && s.articles.length > 0 && <Link className="textlink" to={`/country/${s.country.slug}`}>More from {s.country.name}</Link>}
              </section>
            ))}
          </>
        );
      }}
    </Async>
  );
}

export default function Home() {
  const { user, countries } = useApp();
  const [tab, setTab] = useState("all");
  const [editing, setEditing] = useState(false);
  if (!user) {
    return (
      <Box sx={{ py: 3 }}>
        <Typography variant="h1">News from the countries you choose</Typography>
        <Stack direction="row" spacing={2} sx={{ my: 2 }}>
          <Button variant="contained" component={Link} to="/register">Create your edition</Button>
          <Button component={Link} to="/countries">Browse countries</Button>
        </Stack>
        <Listing url="/news" title="Latest news" />
      </Box>
    );
  }
  const current = countries.find((c) => c.code === tab);
  const version = countries.map((c) => c.code).join() + user.languages.join();
  return (
    <Box sx={{ py: 1 }}>
      <Stack direction="row" sx={{ alignItems: "center", gap: 2, flexWrap: "wrap", borderBottom: 1, borderColor: "divider" }}>
        <Tabs value={current ? tab : "all"} onChange={(_, v) => setTab(v)} variant="scrollable" scrollButtons="auto" sx={{ flex: { xs: "1 1 100%", sm: 1 }, minWidth: 0 }}>
          <Tab value="all" label="All selected countries" />
          {countries.map((c) => <Tab key={c.code} value={c.code} label={c.name} icon={<Flag code={c.code} size={12} />} iconPosition="start" sx={{ minHeight: 48 }} />)}
        </Tabs>
        <Button variant="outlined" size="small" onClick={() => setEditing(true)} className="no-print">Edit countries ({countries.length})</Button>
      </Stack>
      {!countries.length ? <Empty>Choose at least one country to build your front page. Use “Edit countries”.</Empty>
        : current ? <Listing url={`/news/country/${current.slug}`} title={`${current.name} News`}
            header={(d) => d.fallback && <Alert severity="info" sx={{ mb: 2 }}>{d.message}</Alert>} />
          : (
            <>
              <Stack direction="row" sx={{ justifyContent: "flex-end", mt: 2 }}><ViewToggle /></Stack>
              <Box sx={{ mt: 1 }}><FrontPage version={version} /></Box>
            </>
          )}
      <CountryDialog open={editing} onClose={() => setEditing(false)} />
    </Box>
  );
}
