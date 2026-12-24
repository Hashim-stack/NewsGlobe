"""Database-backed job queue, so failures are visible and retryable from the admin panel."""
from psycopg.types.json import Jsonb

from common import db
from common.rpc import call

from . import collect, digest


def enqueue(type_, payload=None, user_id=None, retry_of=None):
    return db.val("INSERT INTO jobs(type,payload,created_by,retry_of) VALUES (%s,%s,%s,%s) RETURNING id",
                  (type_, Jsonb(payload or {}), user_id, retry_of))


def _execute(job):
    p = job["payload"]
    if job["type"] == "collect_source":
        return collect.collect_source(p["source_id"])
    if job["type"] == "collect_all":
        # One job per source so a broken feed fails (and can be retried) on its own.
        ids = [r["id"] for r in db.q("""SELECT s.id FROM news_sources s JOIN countries c ON c.id=s.source_country_id
                                        WHERE s.is_active AND c.is_active ORDER BY s.id""")]
        for sid in ids:
            enqueue("collect_source", {"source_id": sid}, job["created_by"])
        return {"sources_queued": len(ids)}
    if job["type"] == "process_article":
        status = collect.process(p["article_id"])
        if status == "failed":
            raise RuntimeError("Processing failed; see error log")
        return {"status": status}
    if job["type"] == "send_digest":
        return digest.send_all()
    if job["type"] == "retrain_model":
        meta = call("classifier", "train", timeout=3600, **p)
        return {"version": meta["version"], "accuracy": meta["metrics"]["accuracy"]}
    raise ValueError(f"Unknown job type {job['type']}")


def run_next():
    job = db.one("""UPDATE jobs SET status='running', started_at=now() WHERE id=(
                      SELECT id FROM jobs WHERE status='queued' ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1)
                    RETURNING *""")
    if not job:
        return False
    try:
        result = _execute(job)
        db.q("UPDATE jobs SET status='succeeded', result=%s, finished_at=now() WHERE id=%s", (Jsonb(result), job["id"]))
    except Exception as e:
        db.q("UPDATE jobs SET status='failed', error=%s, finished_at=now() WHERE id=%s", (str(e)[:2000], job["id"]))
        db.log_error("collector", f"job {job['id']} ({job['type']}) failed: {e}", {"job_id": job["id"]})
    return True


def schedule_due():
    """Queue a full collection when the configured interval has passed (0 disables it)."""
    if digest.due() and not db.one("SELECT 1 FROM jobs WHERE type='send_digest' AND status IN ('queued','running')"):
        enqueue("send_digest")
    minutes = int(db.setting("collect_interval_minutes", 30))
    if minutes > 0 and not db.one("""SELECT 1 FROM jobs WHERE (type='collect_all' AND created_at > now() - make_interval(mins=>%s))
                                    OR (type LIKE 'collect%%' AND status IN ('queued','running'))""", (minutes,)):
        enqueue("collect_all")
