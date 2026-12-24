import { Box, Button, Stack, Typography } from "@mui/material";
import { Link } from "react-router-dom";
import { fmtDate } from "../api";
import { useApp } from "../context";
import { Flag } from "./common";

/** Publisher country, publisher and date: shown on every article. */
export const Meta = ({ a }) => (
  <Stack direction="row" component="div" sx={{ flexWrap: "wrap", columnGap: 1.5, alignItems: "center", color: "text.secondary", fontSize: 13 }}>
    <Box component="span" sx={{ display: "inline-flex", gap: 0.75, alignItems: "center" }} title="Publisher's country">
      <Flag code={a.source_country.code} size={11} />{a.source_country.name}
    </Box>
    <strong>{a.publisher_name}</strong>
    <time dateTime={a.published_at}>{fmtDate(a.published_at)}</time>
  </Stack>
);

export const About = ({ a }) => a.news_countries.length > 0 && (
  <Typography component="div" variant="caption" color="text.secondary">
    About {a.news_countries.map((c) => c.name).join(", ")}
    {a.duplicate_count > 0 && <>. <Link className="textlink" to={`/article/${a.id}/compare`}>Compare {a.duplicate_count + 1} reports</Link></>}
  </Typography>
);

export function SaveButton({ id }) {
  const { user, saved, toggleSaved } = useApp();
  if (!user) return null;
  const on = saved.includes(id);
  return <Button size="small" aria-pressed={on} onClick={() => toggleSaved(id)} sx={{ px: 0, minWidth: 0, mt: 0.5 }}>{on ? "Saved" : "Save"}</Button>;
}

export function ArticleCard({ a, variant = "normal", fromRec = false }) {
  const lead = variant === "lead";
  return (
    <Box component="article" sx={{ py: 1.75, borderTop: 1, borderColor: "divider" }}>
      <Link to={`/article/${a.id}`} state={{ fromRec }}>
        {a.image_url && variant !== "compact" && (
          <Box component="img" src={a.image_url} alt="" loading="lazy" referrerPolicy="no-referrer"
            onError={(e) => { e.currentTarget.style.display = "none"; }}
            sx={{ width: "100%", aspectRatio: "16/9", objectFit: "cover", mb: 1 }} />
        )}
        <Typography variant={lead ? "h1" : variant === "compact" ? "h4" : "h3"} component="h3" sx={{ mb: 0.75 }}>{a.title}</Typography>
      </Link>
      {variant !== "compact" && a.summary && (
        <Typography sx={{ fontFamily: '"Source Serif 4 Variable", serif', mb: 1, maxWidth: "68ch", display: "-webkit-box", WebkitLineClamp: lead ? 5 : 3, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
          {a.summary}
        </Typography>
      )}
      <Meta a={a} />
      {variant !== "compact" && <About a={a} />}
      <Box><SaveButton id={a.id} /></Box>
    </Box>
  );
}

export const CardGrid = ({ items, columns = 3 }) => (
  <Box sx={{ display: "grid", columnGap: 3, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr", md: `repeat(${columns}, minmax(0, 1fr))` } }}>
    {items.map((a) => <ArticleCard key={a.id} a={a} />)}
  </Box>
);

export function PaperColumns({ items, lead = false }) {
  return (
    <div className="columns">
      {items.map((a, i) => (
        <article key={a.id} className={lead && i === 0 ? "lead" : undefined}>
          <Link to={`/article/${a.id}`}><h3>{a.title}</h3></Link>
          {a.summary && <p lang={a.language}>{a.summary}</p>}
          <div className="byline">
            <Flag code={a.source_country.code} size={10} />
            <span>{a.source_country.name}, {a.publisher_name}, {fmtDate(a.published_at)}</span>
          </div>
        </article>
      ))}
    </div>
  );
}

export function Broadsheet({ sections, countries }) {
  return (
    <div className="broadsheet">
      <div className="masthead"><h1>The NewsGlobe</h1></div>
      <div className="dateline">
        <span>{new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</span>
        <span>Edition for {countries.map((c) => c.name).join(", ") || "the world"}</span>
      </div>
      {sections.map((s, i) => (
        <section className="paper-section" key={s.key}>
          <h2>{s.country && <Flag code={s.country.code} />}{s.title}</h2>
          {s.message && <p><em>{s.message}</em></p>}
          {s.articles.length ? <PaperColumns items={s.articles} lead={i === 0} /> : !s.message && <p><em>Nothing to print here yet.</em></p>}
        </section>
      ))}
    </div>
  );
}
