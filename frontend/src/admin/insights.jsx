import { Alert, Box, Button, Chip, Typography, useTheme } from "@mui/material";
import { BarChart } from "@mui/x-charts/BarChart";
import { LineChart } from "@mui/x-charts/LineChart";
import { useState } from "react";
import { api, fmtTime } from "../api";
import { Async, Empty, Flag, useFetch } from "../components/common";
import { Columns, DataTable, Section, SimpleTable, Stats, Title, useAction, useConfirm } from "./shared";
import { ArticleDialog } from "./manage";

const pct = (v) => (v == null ? "No data" : `${(v * 100).toFixed(1)}%`);

function Bars({ rows, label = "name", value = "count", name = "Articles", horizontal }) {
  const color = useTheme().palette.primary.main;
  if (!rows.length || rows.every((r) => !r[value])) return <Empty>No data recorded yet.</Empty>;
  const band = [{ scaleType: "band", data: rows.map((r) => String(r[label])), ...(horizontal && { width: 120 }) }];
  return <BarChart height={horizontal ? Math.max(200, rows.length * 28 + 60) : 240} layout={horizontal ? "horizontal" : "vertical"}
    {...(horizontal ? { yAxis: band } : { xAxis: band })} series={[{ data: rows.map((r) => Number(r[value])), label: name, color }]} hideLegend />;
}
function Line({ rows, series }) {
  const primary = useTheme().palette.primary.main;
  if (!rows.length) return <Empty>No data recorded yet.</Empty>;
  return <LineChart height={240} xAxis={[{ scaleType: "point", data: rows.map((r) => r.date.slice(5)) }]} yAxis={[{ min: 0 }]}
    series={series.map(([key, label, color]) => ({ data: rows.map((r) => r[key]), label, color: color || primary, curve: "linear" }))} />;
}

export function Dashboard() {
  const state = useFetch("/admin/dashboard");
  return (
    <>
      <Title actions={<Button onClick={state.reload}>Refresh</Button>}>Dashboard</Title>
      <Async state={state}>
        {(d) => (
          <>
            <Stats items={[["Total users", d.users.total], ["Active in last 7 days", d.users.active_7d], ["Registrations in last 7 days", d.users.new_7d],
              ["Total articles", d.articles.total], ["Collected today", d.articles.today], ["Duplicates detected", d.articles.duplicates],
              ["Classified", d.articles.processed], ["Unclassified", d.articles.unclassified], ["Classification failures", d.articles.failed],
              ["Active sources", `${d.sources.active} of ${d.sources.total}`], ["Failing sources", d.sources.failing], ["Failed jobs", d.jobs.failed],
              ["Recommendations shown, 30 days", d.recommendations.impressions], ["Recommendation click rate", pct(d.recommendations.ctr)]]} />
            <Columns>
              <Section title="Articles collected per day"><Line rows={d.collection_daily} series={[["count", "Articles"]]} /></Section>
              <Section title="Articles by category"><Bars rows={d.by_category} horizontal /></Section>
              <Section title="Articles by story country"><Bars rows={d.by_country} horizontal /></Section>
              <Section title="Recent errors">
                <SimpleTable rows={d.recent_errors} empty="No errors recorded." columns={[
                  { label: "When", render: (r) => fmtTime(r.created_at) }, { label: "Service", render: (r) => r.service }, { label: "Message", render: (r) => r.message }]} />
              </Section>
            </Columns>
          </>
        )}
      </Async>
    </>
  );
}

export function Analytics() {
  const state = useFetch("/admin/analytics");
  const count = (label) => [{ label: "Name", render: (r) => r.name }, { label, render: (r) => r.count }];
  return (
    <>
      <Title>Analytics</Title>
      <Async state={state}>
        {(d) => (
          <Columns>
            <Section title="Registrations, last 30 days"><Line rows={d.registrations} series={[["count", "Users"]]} /></Section>
            <Section title="Daily article collection"><Line rows={d.collection_daily} series={[["count", "Articles"]]} /></Section>
            <Section title="Weekly article collection"><Bars rows={d.collection_weekly} label="date" /></Section>
            <Section title="Recommendation clicks by day"><Line rows={d.ctr_daily} series={[["impressions", "Shown", "#8a8f98"], ["clicks", "Clicked"]]} />
              <Typography variant="body2">30-day click rate: {pct(d.recommendations.ctr)}</Typography></Section>
            <Section title="Most-read articles">
              <SimpleTable rows={d.most_read} columns={[{ label: "Title", render: (r) => r.title }, { label: "Publisher", render: (r) => r.publisher_name },
                { label: "Opens", render: (r) => r.opens }, { label: "Seconds read", render: (r) => r.seconds }]} />
            </Section>
            <Section title="Most popular categories"><Bars rows={d.categories} name="Opens" horizontal /></Section>
            <Section title="Most-read countries"><SimpleTable rows={d.countries} columns={count("Opens")} /></Section>
            <Section title="Top-performing sources"><SimpleTable rows={d.sources} columns={count("Opens")} /></Section>
            <Section title="Countries users follow"><Bars rows={d.country_preferences} name="Followers" horizontal /></Section>
            <Section title="Categories users follow"><Bars rows={d.category_preferences} name="Followers" horizontal /></Section>
          </Columns>
        )}
      </Async>
    </>
  );
}

export function ML() {
  const state = useFetch("/admin/ml/statistics");
  const { run, version } = useAction();
  const confirm = useConfirm();
  const [editing, setEditing] = useState(null);
  const act = (req, msg) => run(req, msg).then((r) => r && state.reload());
  return (
    <>
      <Title actions={<Button variant="contained" onClick={() => confirm({ title: "Retrain the classifier?", action: "Start retraining",
        body: "A new candidate model is trained on AG News plus your manual category corrections, then scored on the held-out test set. The live model does not change until you activate the candidate.",
        run: () => act(api.post("/admin/ml/retrain"), "Retraining queued. Follow it under System monitoring.") })}>Retrain model</Button>}>Machine learning</Title>
      <Async state={state}>
        {(d) => (
          <>
            <Stats items={[["Duplicate threshold (TF-IDF cosine)", d.duplicates.threshold], ["Duplicates found", d.duplicates.total],
              ["Mean CNN confidence", pct(d.classification.avg_confidence)], ["Waiting for review", d.review_count],
              ["Recommendation click rate", pct(d.recommendations.ctr)], ["Recommendation clicks", d.recommendations.clicks],
              ["Mean reading time (s)", d.recommendations.avg_read_seconds]]} />
            <Section title="Model versions">
              {!d.models.length && <Alert severity="warning">No model has been trained, so there are no accuracy figures to show.</Alert>}
              <SimpleTable rows={d.models} empty="No trained models." columns={[
                { label: "Version", render: (m) => m.version }, { label: "Trained", render: (m) => fmtTime(m.trained_at) },
                { label: "Test accuracy", render: (m) => pct(m.metrics.accuracy) }, { label: "Macro F1", render: (m) => pct(m.metrics.macro_f1) },
                { label: "Evaluated on", render: (m) => `${m.metrics.test_samples} articles, ${m.metrics.dataset}` },
                { label: "Per-category F1", render: (m) => Object.entries(m.metrics.per_class).map(([k, v]) => `${k} ${pct(v.f1)}`).join(", ") },
                { label: "Status", render: (m) => m.status === "active" ? <Chip color="primary" size="small" label="Active" /> :
                  <Button size="small" onClick={() => confirm({ title: `Activate ${m.version}?`, action: "Activate",
                    body: `New articles will be classified by this model (test accuracy ${pct(m.metrics.accuracy)}).`,
                    run: () => act(api.post(`/admin/ml/models/${m.id}/activate`), "Model activated") })}>Activate</Button> }]} />
            </Section>
            <Columns>
              <Section title="Similarity to the closest earlier story"><Bars rows={d.duplicates.similarity_histogram} label="bucket" /></Section>
              <Section title="CNN confidence"><Bars rows={d.classification.confidence_histogram} label="bucket" /></Section>
              <Section title="Processing results"><Bars rows={d.classification.status} horizontal /></Section>
              <Section title="How categories were assigned"><Bars rows={d.classification.method} horizontal /></Section>
            </Columns>
            <Section title="Recent duplicates">
              <SimpleTable rows={d.duplicates.recent} empty="No duplicates detected yet." columns={[
                { label: "Duplicate", render: (r) => `${r.publisher_name}: ${r.title}` }, { label: "Original", render: (r) => `${r.original_publisher}: ${r.original_title}` },
                { label: "Similarity", render: (r) => r.similarity?.toFixed(3) ?? "Set by admin" },
                { label: "", render: (r) => <Button size="small" onClick={() => setEditing(r.id)}>Review</Button> }]} />
            </Section>
          </>
        )}
      </Async>
      <Section title="Failed and unclassified articles">
        {["failed", "unclassified"].map((s) => (
          <Box key={s} sx={{ mb: 2 }}>
            <Typography variant="h4" component="h3" sx={{ mb: 1, textTransform: "capitalize" }}>{s}</Typography>
            <DataTable url={`/admin/articles?processing_status=${s}`} version={version} columns={[
              { label: "Title", render: (r) => r.title }, { label: "Publisher", render: (r) => r.publisher_name },
              { label: "CNN confidence", render: (r) => pct(r.category_confidence) },
              { label: "", render: (r) => <><Button size="small" onClick={() => setEditing(r.id)}>Assign category</Button>
                <Button size="small" onClick={() => run(api.post(`/admin/articles/${r.id}/reprocess`), "Reprocessing queued")}>Reprocess</Button></> }]} />
          </Box>
        ))}
      </Section>
      {editing && <ArticleDialog id={editing} onClose={() => setEditing(null)} run={(a, b) => act(a, b)} />}
    </>
  );
}

export function Monitoring() {
  const health = useFetch("/admin/services/health");
  const { run, version } = useAction();
  return (
    <>
      <Title actions={<><Button onClick={health.reload}>Refresh health</Button>
        <Button variant="contained" onClick={() => run(api.post("/admin/jobs"), "Collection queued for all active sources")}>Collect from all sources</Button></>}>System monitoring</Title>
      <Async state={health}>
        {(d) => (
          <>
            <Alert severity={d.json_rpc === "ok" ? "success" : "error"} sx={{ mb: 2 }}>
              {d.json_rpc === "ok" ? "JSON-RPC: every service is answering." : "JSON-RPC: at least one service is not answering."}
            </Alert>
            <Section title="Services">
              <SimpleTable rows={d.services} rowKey={(s) => s.name} columns={[{ label: "Service", render: (s) => s.name },
                { label: "Status", render: (s) => <Chip size="small" label={s.status} color={s.status === "ok" ? "success" : s.status === "down" ? "error" : "warning"} /> },
                { label: "Response time", render: (s) => (s.latency_ms != null ? `${s.latency_ms} ms` : "No response") },
                { label: "Details", render: (s) => s.detail || s.model || (s.queued_jobs != null ? `${s.queued_jobs} jobs queued` : "") }]} />
            </Section>
          </>
        )}
      </Async>
      <Section title="Background jobs">
        <Button size="small" onClick={() => run(Promise.resolve(), "Job list refreshed")}>Refresh jobs</Button>
        <DataTable url="/admin/jobs" version={version}
          filters={[{ name: "status", label: "Status", options: ["queued", "running", "succeeded", "failed"].map((s) => [s, s]) }]}
          columns={[{ label: "ID", render: (j) => j.id }, { label: "Job", render: (j) => `${j.type.replaceAll("_", " ")}${j.source_name ? `: ${j.source_name}` : ""}` },
            { label: "Status", render: (j) => j.status }, { label: "Created", render: (j) => fmtTime(j.created_at) },
            { label: "Result or error", render: (j) => <Box sx={{ maxWidth: 420, wordBreak: "break-word" }}>{j.error || (j.result && JSON.stringify(j.result))}</Box> },
            { label: "", render: (j) => j.status === "failed" && <Button size="small" onClick={() => run(api.post(`/admin/jobs/${j.id}/retry`), "Retry queued")}>Retry</Button> }]} />
      </Section>
      <Section title="Error log">
        <SimpleTable rows={health.data?.errors || []} empty="No errors recorded." columns={[{ label: "When", render: (r) => fmtTime(r.created_at) },
          { label: "Service", render: (r) => r.service }, { label: "Message", render: (r) => r.message }]} />
      </Section>
    </>
  );
}
