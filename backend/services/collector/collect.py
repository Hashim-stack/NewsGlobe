"""Fetch -> normalize -> tag countries -> dedup -> classify -> save."""
import calendar
import datetime as dt
import html
import re

import feedparser
from psycopg.types.json import Jsonb

from common import db, net
from common.rpc import RPCError, call

from . import cleanup, geo

CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
TAGS = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.S | re.I)


def clean(text, limit):
    text = html.unescape(TAGS.sub(" ", html.unescape(text or "")))
    return re.sub(r"\s+", " ", CONTROL.sub("", TAGS.sub(" ", text))).strip()[:limit]


def _image(e):
    for key in ("media_content", "media_thumbnail", "enclosures"):
        for m in e.get(key) or []:
            u = m.get("url") or m.get("href")
            if u and u.startswith("https://") and (key != "enclosures" or str(m.get("type", "")).startswith("image/")):
                return CONTROL.sub("", u)[:1000]


def normalize(feed_bytes, max_items=50):
    parsed = feedparser.parse(feed_bytes)
    if not parsed.entries and (parsed.bozo or not parsed.get("version")):
        raise ValueError("Response is not a valid RSS/Atom feed")
    now = dt.datetime.now(dt.timezone.utc)
    items = []
    for e in parsed.entries[:max_items]:
        title, link = clean(e.get("title"), 300), CONTROL.sub("", e.get("link") or "").strip()
        if not title or not link.startswith(("http://", "https://")):
            continue
        t = e.get("published_parsed") or e.get("updated_parsed")
        published = now
        if t and t.tm_year >= 2000:  # feeds sometimes send 1970 or year 1; Windows cannot even convert those
            published = dt.datetime.fromtimestamp(calendar.timegm(t), dt.timezone.utc)
        items.append({"title": title, "summary": clean(e.get("summary"), 800), "url": link[:2000],
                      "canonical_url": net.canonical_url(link)[:2000], "published_at": min(published, now),
                      "image_url": _image(e)})
    return items


def test_feed(url):
    try:
        items = normalize(net.fetch(url))
        if not items:
            return {"ok": False, "error": "Feed has no usable entries", "items": 0}
        return {"ok": True, "items": len(items), "sample": [i["title"] for i in items[:3]],
                "newest": max(i["published_at"] for i in items).isoformat()}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:500], "items": 0}


def set_countries(conn, article_id, entries):
    """entries: [(country_id, method, score)], first is the primary story country."""
    for cid, method, score in entries:
        conn.execute("""INSERT INTO article_countries VALUES (%s,%s,%s,%s)
                        ON CONFLICT (article_id,country_id) DO NOTHING""", (article_id, cid, method, score))


def store(source, item):
    """Insert one normalized item as 'pending'. Returns its id, or None if this URL is already known."""
    ids = {r["iso2_code"]: r["id"] for r in db.q("SELECT id,iso2_code FROM countries")}
    found = [(ids[iso], "text", score) for iso, score in geo.detect(item["title"], item["summary"]) if iso in ids]
    # Publisher country is never assumed. Only feeds an admin marked "domestic" fill the gap, and it is labelled.
    if not found and source["is_domestic"]:
        found = [(source["source_country_id"], "domestic_feed", 1)]
    with db.tx() as c:
        row = c.execute("""INSERT INTO articles(source_id,publisher_name,source_country_id,news_country_id,language,
              title,summary,url,canonical_url,image_url,published_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (canonical_url) DO NOTHING RETURNING id""",
                        (source["id"], source["name"], source["source_country_id"], found[0][0] if found else None,
                         source["language"], item["title"], item["summary"], item["url"], item["canonical_url"],
                         item["image_url"], item["published_at"])).fetchone()
        if not row:
            return None
        set_countries(c, row["id"], found)
        return row["id"]


def process(article_id):
    """Duplicate detection first; only unique articles go to the CNN."""
    a = db.one("""SELECT a.*, c.slug AS source_category, c.id AS source_category_id FROM articles a
                  LEFT JOIN news_sources s ON s.id=a.source_id LEFT JOIN categories c ON c.id=s.category_id
                  WHERE a.id=%s""", (article_id,))
    try:
        d = call("dedup", "check", article_id=article_id)
        if d["duplicate_of"]:
            with db.tx() as c:
                c.execute("""UPDATE articles SET processing_status='duplicate', duplicate_of=%s, similarity=%s
                             WHERE id=%s""", (d["duplicate_of"], d["score"], article_id))
                c.execute("""INSERT INTO article_countries SELECT %s,country_id,method,score FROM article_countries
                             WHERE article_id=%s ON CONFLICT DO NOTHING""", (d["duplicate_of"], article_id))
                c.execute("""UPDATE articles SET news_country_id=COALESCE(news_country_id,
                             (SELECT news_country_id FROM articles WHERE id=%s)) WHERE id=%s""",
                          (article_id, d["duplicate_of"]))
            return "duplicate"
        db.q("UPDATE articles SET similarity=%s WHERE id=%s", (d["score"], article_id))
        pred, predicted_id, confidence, version = None, None, None, None
        if a["language"] == "en":  # the model is trained on English only
            res = call("classifier", "classify", texts=[f"{a['title']} {a['summary']}"])
            pred, version = res["results"][0], res["version"]
            predicted_id = db.val("SELECT id FROM categories WHERE slug=%s", (pred["category"],))
            confidence = pred["confidence"]
        if a["source_category_id"]:  # a section feed (e.g. Health) is more reliable than a 4-class model
            category, method = a["source_category_id"], "source"
        elif pred and confidence >= float(db.setting("classification_min_confidence", 0.55)):
            category, method = predicted_id, "cnn"
        else:
            category, method = None, "none"
        db.q("""UPDATE articles SET category_id=%s, category_method=%s, predicted_category_id=%s,
                category_confidence=%s, model_version=%s, processing_status=%s WHERE id=%s""",
             (category, method, predicted_id, confidence, version,
              "processed" if category else "unclassified", article_id))
        return "processed" if category else "unclassified"
    except RPCError as e:
        db.q("UPDATE articles SET processing_status='failed' WHERE id=%s", (article_id,))
        db.log_error("collector", f"processing article {article_id}: {e}", {"article_id": article_id})
        return "failed"


def collect_source(source_id):
    source = db.one("SELECT * FROM news_sources WHERE id=%s", (source_id,))
    if not source:
        raise ValueError("Source not found")
    try:
        items = normalize(net.fetch(source["rss_url"]), int(db.setting("max_items_per_feed", 50)))
    except Exception as e:
        error = f"{type(e).__name__}: {e}"[:500]
        db.q("""UPDATE news_sources SET last_fetched_at=now(), last_error=%s,
                consecutive_failures=consecutive_failures+1 WHERE id=%s""", (error, source_id))
        db.q("INSERT INTO source_fetches(source_id,ok,error) VALUES (%s,false,%s)", (source_id, error))
        raise ValueError(f"{source['name']}: {error}")
    keep_days = cleanup.days()
    if keep_days > 0:  # do not store again what the cleanup would remove
        oldest = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=keep_days)
        items = [i for i in items if i["published_at"] >= oldest]
    stats = {"items": len(items), "new": 0, "duplicate": 0, "processed": 0, "unclassified": 0, "failed": 0}
    for item in sorted(items, key=lambda i: i["published_at"]):
        article_id = store(source, item)
        if article_id:
            stats["new"] += 1
            stats[process(article_id)] += 1
    db.q("""UPDATE news_sources SET last_fetched_at=now(), last_success_at=now(), last_error=NULL,
            consecutive_failures=0 WHERE id=%s""", (source_id,))
    db.q("INSERT INTO source_fetches(source_id,ok,items,new_items,duplicates) VALUES (%s,true,%s,%s,%s)",
         (source_id, stats["items"], stats["new"], stats["duplicate"]))
    return stats
