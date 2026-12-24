"""Remove old news and old logs so a small free database never fills up."""
from common import db

# Duplicates go together with their original, otherwise a hidden story's copy would reappear.
# Anything a reader saved stays.
OLD_ARTICLES = """
WITH old AS (
    SELECT id FROM articles
    WHERE collected_at < now() - make_interval(days=>%(d)s) AND published_at < now() - make_interval(days=>%(d)s))
DELETE FROM articles a
WHERE (a.id IN (SELECT id FROM old) OR a.duplicate_of IN (SELECT id FROM old))
  AND NOT EXISTS (SELECT 1 FROM bookmarks b WHERE b.article_id=a.id
                  OR b.article_id IN (SELECT id FROM articles x WHERE x.duplicate_of=a.id))
RETURNING a.id"""

LOGS = {"source_fetches": "created_at", "error_logs": "created_at", "jobs": "created_at",
        "recommendation_impressions": "shown_on", "article_events": "created_at"}


def days():
    return int(db.setting("retention_days", 30))


def run():
    d = days()
    if d <= 0:
        return {"articles": 0}
    removed = len(db.q(OLD_ARTICLES, {"d": d}))
    for table, column in LOGS.items():
        keep = " AND status NOT IN ('queued','running')" if table == "jobs" else ""
        db.q(f"DELETE FROM {table} WHERE {column} < now() - make_interval(days=>%s){keep}", (d,))
    return {"articles": removed}
