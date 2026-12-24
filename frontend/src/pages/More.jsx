import { Box, Pagination, Typography } from "@mui/material";
import { useState } from "react";
import { Navigate, useParams } from "react-router-dom";
import { ArticleCard, CardGrid } from "../components/articles";
import { Async, Empty, useFetch } from "../components/common";
import { useApp } from "../context";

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
