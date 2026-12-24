import { Box, Button, Typography } from "@mui/material";
import { useEffect, useRef } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "../api";
import { Meta, SaveButton } from "../components/articles";
import { Async, Flag, useFetch } from "../components/common";
import { useApp } from "../context";
import { serif } from "../theme";

/** Records the open, then the seconds the page was actually visible. */
function useReadingTime(id, userId, fromRec) {
  const sent = useRef(null);
  useEffect(() => {
    if (!userId || !id) return;
    if (sent.current !== id) {
      sent.current = id;
      api.post(`/news/${id}/events`, { event: "click", from_recommendation: fromRec }).catch(() => {});
    }
    let total = 0;
    let since = document.hidden ? null : Date.now();
    const pause = () => { if (since) total += Date.now() - since; since = null; };
    const flush = () => {
      pause();
      const seconds = Math.min(Math.round(total / 1000), 3600);
      total = 0;
      if (seconds >= 3) {
        fetch(`/api/news/${id}/events`, {
          method: "POST", keepalive: true, credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-Requested-With": "newsglobe" },
          body: JSON.stringify({ event: "read", duration_seconds: seconds, from_recommendation: fromRec }),
        }).catch(() => {});
      }
    };
    const visibility = () => { if (document.hidden) flush(); else since = Date.now(); };
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("pagehide", flush);
    return () => {
      flush();
      document.removeEventListener("visibilitychange", visibility);
      window.removeEventListener("pagehide", flush);
    };
  }, [id, userId, fromRec]);
}

export default function Article() {
  const { id } = useParams();
  const { user } = useApp();
  const fromRec = !!useLocation().state?.fromRec;
  const state = useFetch(`/news/${id}`);
  useReadingTime(state.data?.id, user?.id, fromRec);
  return (
    <Async state={state}>
      {(a) => (
        <Box component="article" sx={{ maxWidth: 720, mx: "auto", py: 4 }}>
          <Typography variant="h1" sx={{ mb: 2 }}>{a.title}</Typography>
          <Meta a={a} />
          {a.image_url && <Box component="img" src={a.image_url} alt="" referrerPolicy="no-referrer" sx={{ width: "100%", mt: 2 }} />}
          <Typography sx={{ fontFamily: serif, fontSize: 20, lineHeight: 1.65, my: 3 }}>{a.summary || "This feed provides only a headline."}</Typography>
          <Button variant="contained" href={a.url} target="_blank" rel="noreferrer"
            onClick={() => user && api.post(`/news/${a.id}/events`, { event: "outbound" }).catch(() => {})}>
            Read the full story at {a.publisher_name}
          </Button>
          <Box sx={{ display: "flex", gap: 3, mt: 1, alignItems: "center" }}>
            <SaveButton id={a.id} />
            <Link className="textlink" to={`/article/${a.id}/compare`}>Compare coverage</Link>
          </Box>
          <Box sx={{ mt: 4, borderTop: 1, borderColor: "divider", pt: 2 }}>
            <Typography variant="body2" sx={{ mb: 1 }}>Published by {a.publisher_name}, based in {a.source_country.name}.{a.category && ` Filed under ${a.category}.`}</Typography>
            {a.news_countries.length > 0 && (
              <Box sx={{ display: "flex", flexWrap: "wrap", gap: 2, alignItems: "center" }}>
                <Typography variant="body2">Story is about</Typography>
                {a.news_countries.map((c) => (
                  <Link key={c.code} to={`/country/${c.slug}`} className="textlink"><Flag code={c.code} size={12} /> {c.name}</Link>
                ))}
              </Box>
            )}
          </Box>
          {a.also_reported_by.length > 0 && (
            <Box sx={{ mt: 3 }}>
              <Typography variant="h3" sx={{ mb: 1 }}>Also reported by</Typography>
              {a.also_reported_by.map((d) => (
                <Typography key={d.url} sx={{ py: 0.75, borderTop: 1, borderColor: "divider" }}>
                  <a className="textlink" href={d.url} target="_blank" rel="noreferrer">{d.publisher_name}</a>: {d.title}
                </Typography>
              ))}
            </Box>
          )}
        </Box>
      )}
    </Async>
  );
}
