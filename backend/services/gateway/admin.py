"""Admin REST API. Every route on this router requires an administrator (checked against the database)."""
import datetime as dt
import time
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg import errors
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from common import db, net
from common.rpc import RPCError, call
from common.visibility import VISIBLE, WINDOW
from services.collector.jobs import enqueue

from .deps import admin_user, like, paged, paging
from .public import country_ids, preferences, my_countries

router = APIRouter(prefix="/api/admin", dependencies=[Depends(admin_user)])


def audit(admin, action, entity=None, entity_id=None, details=None, conn=None):
    sql = "INSERT INTO audit_logs(admin_id,action,entity_type,entity_id,details) VALUES (%s,%s,%s,%s,%s)"
    args = (admin["id"], action, entity, None if entity_id is None else str(entity_id), Jsonb(details or {}))
    conn.execute(sql, args) if conn else db.q(sql, args)


def wake():
    try:
        call("collector", "wake", timeout=3)
    except RPCError:
        pass  # job stays queued and runs when the collector is back


def get_or_404(table, id_):  # table is always a literal from this module
    row = db.one(f"SELECT * FROM {table} WHERE id=%s", (id_,))
    if not row or row.get("deleted_at"):
        raise HTTPException(404, "Record not found")
    return row


def filters(pairs):
    where, params = ["true"], {}
    for clause, key, value in pairs:
        if value not in (None, ""):
            where.append(clause)
            params[key] = value
    return " WHERE " + " AND ".join(where), params


def listing(select, count_from, where, params, order, pg):
    total = db.val(f"SELECT count(*) FROM {count_from}{where}", params)
    rows = db.q(f"{select}{where} ORDER BY {order} LIMIT %(limit)s OFFSET %(offset)s",
                {**params, "limit": pg["limit"], "offset": pg["offset"]})
    return paged(rows, total, pg)


def series(sql_table, column, days=30, extra="true"):
    return db.q(f"""SELECT to_char(d,'YYYY-MM-DD') AS date, count(t.{column}) AS count
        FROM generate_series(current_date-{int(days) - 1}, current_date, '1 day') d
        LEFT JOIN {sql_table} t ON t.{column} >= d AND t.{column} < d + interval '1 day' AND {extra}
        GROUP BY d ORDER BY d""")


def rec_metrics():
    r = db.one("""SELECT count(*) AS impressions, count(clicked_at) AS clicks FROM recommendation_impressions
                  WHERE shown_on > current_date-30""")
    r["ctr"] = round(r["clicks"] / r["impressions"], 4) if r["impressions"] else None
    r["reads"] = db.val("""SELECT count(*) FROM article_events WHERE event='read' AND from_recommendation
                           AND created_at > now()-interval '30 days'""")
    r["avg_read_seconds"] = db.val("""SELECT round(avg(duration_seconds))::int FROM article_events
        WHERE event='read' AND created_at > now()-interval '30 days'""")
    return r


@router.get("/dashboard")
def dashboard():
    return {
        "users": db.one("""SELECT count(*) AS total,
            count(*) FILTER (WHERE last_active_at > now()-interval '7 days') AS active_7d,
            count(*) FILTER (WHERE created_at >= current_date) AS new_today,
            count(*) FILTER (WHERE created_at > now()-interval '7 days') AS new_7d FROM users"""),
        "articles": db.one("""SELECT count(*) FILTER (WHERE deleted_at IS NULL) AS total,
            count(*) FILTER (WHERE collected_at >= current_date) AS today,
            count(*) FILTER (WHERE processing_status='duplicate') AS duplicates,
            count(*) FILTER (WHERE processing_status='processed') AS processed,
            count(*) FILTER (WHERE processing_status='unclassified') AS unclassified,
            count(*) FILTER (WHERE processing_status='failed') AS failed,
            count(*) FILTER (WHERE category_method='cnn') AS by_cnn,
            count(*) FILTER (WHERE category_method='source') AS by_source,
            count(*) FILTER (WHERE category_method='manual') AS by_manual FROM articles"""),
        "by_country": db.q("""SELECT c.name,c.flag_emoji AS flag,count(*) AS count FROM article_countries x
            JOIN countries c ON c.id=x.country_id JOIN articles a ON a.id=x.article_id
            WHERE a.deleted_at IS NULL AND a.duplicate_of IS NULL GROUP BY c.id ORDER BY 3 DESC, 1 LIMIT 12"""),
        "by_category": db.q("""SELECT COALESCE(c.name,'Unclassified') AS name,count(*) AS count FROM articles a
            LEFT JOIN categories c ON c.id=a.category_id WHERE a.deleted_at IS NULL AND a.duplicate_of IS NULL
            GROUP BY c.name ORDER BY 2 DESC"""),
        "sources": db.one("""SELECT count(*) AS total, count(*) FILTER (WHERE is_active) AS active,
            count(*) FILTER (WHERE is_active AND consecutive_failures>0) AS failing,
            count(*) FILTER (WHERE is_active AND last_success_at IS NULL) AS never_fetched FROM news_sources"""),
        "recommendations": rec_metrics(),
        "collection_daily": series("articles", "collected_at", 14),
        "jobs": db.one("""SELECT count(*) FILTER (WHERE status='failed') AS failed,
            count(*) FILTER (WHERE status='queued') AS queued,
            count(*) FILTER (WHERE status='running') AS running FROM jobs"""),
        "recent_errors": db.q("SELECT * FROM error_logs ORDER BY id DESC LIMIT 8"),
    }


# ---- users
USER_COLS = "u.id,u.name,u.email,u.role,u.status,u.created_at,u.last_active_at,u.onboarded"


@router.get("/users")
def users(q: str = "", role: str = "", status: str = "", sort: Literal["name", "email", "created_at", "last_active_at",
          "role", "status"] = "created_at", order: Literal["asc", "desc"] = "desc", pg=Depends(paging)):
    where, p = filters([("(u.name ILIKE %(q)s OR u.email ILIKE %(q)s)", "q", like(q) if q else ""),
                        ("u.role=%(role)s", "role", role), ("u.status=%(status)s", "status", status)])
    return listing(f"SELECT {USER_COLS} FROM users u", "users u", where, p,
                   f"u.{sort} {order} NULLS LAST, u.id", pg)


@router.get("/users/{user_id}")
def user_detail(user_id: int):
    u = get_or_404("users", user_id)
    prefs = preferences(user_id)
    return {"user": {k: u[k] for k in ("id", "name", "email", "role", "status", "created_at", "last_active_at",
                                       "onboarded", "intl_discovery")},
            "countries": my_countries(user_id), "categories": prefs["categories"], "publishers": prefs["publishers"],
            "history": db.q("""SELECT e.id,e.event,e.duration_seconds,e.from_recommendation,e.created_at,
                a.id AS article_id,a.title,a.publisher_name FROM article_events e JOIN articles a ON a.id=e.article_id
                WHERE e.user_id=%s ORDER BY e.id DESC LIMIT 100""", (user_id,))}


class Status(BaseModel):
    status: Literal["active", "inactive", "suspended"]


class Role(BaseModel):
    role: Literal["user", "admin"]


def change_user(admin, user_id, column, value):  # column is "role" or "status"
    if user_id == admin["id"]:
        raise HTTPException(409, f"You cannot change your own {column}")
    with db.tx() as c:
        # Lock the admin rows so two concurrent demotions cannot remove the last administrator.
        admins = [r["id"] for r in c.execute(
            "SELECT id FROM users WHERE role='admin' AND status='active' ORDER BY id FOR UPDATE").fetchall()]
        if admin["id"] not in admins:
            raise HTTPException(403, "Administrator access required")
        row = c.execute("SELECT * FROM users WHERE id=%s FOR UPDATE", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, "User not found")
        if row[column] != value:
            c.execute(f"UPDATE users SET {column}=%s, token_version=token_version+1 WHERE id=%s", (value, user_id))
            audit(admin, f"user.{column}", "user", user_id, {"from": row[column], "to": value}, c)
    return {"id": user_id, column: value}


@router.patch("/users/{user_id}/status")
def user_status(user_id: int, body: Status, admin=Depends(admin_user)):
    return change_user(admin, user_id, "status", body.status)


@router.patch("/users/{user_id}/role")
def user_role(user_id: int, body: Role, admin=Depends(admin_user)):
    return change_user(admin, user_id, "role", body.role)


# ---- articles
ARTICLE_SELECT = """SELECT CASE WHEN a.moderation_status='published' AND a.duplicate_of IS NULL
    AND a.collected_at > now() - """ + WINDOW + """ THEN a.collected_at + """ + WINDOW + """ END AS publishes_at, a.id,a.title,a.publisher_name,a.source_id,a.language,a.published_at,a.collected_at,
  a.processing_status,a.moderation_status,a.category_id,c.name AS category,a.category_method,a.category_confidence,
  a.similarity,a.duplicate_of,a.url,sc.name AS source_country,sc.flag_emoji AS source_flag,
  COALESCE((SELECT json_agg(json_build_object('code',k.iso2_code,'name',k.name,'flag',k.flag_emoji,'method',x.method)
    ORDER BY x.score DESC) FROM article_countries x JOIN countries k ON k.id=x.country_id WHERE x.article_id=a.id),'[]')
    AS news_countries
  FROM articles a JOIN countries sc ON sc.id=a.source_country_id LEFT JOIN categories c ON c.id=a.category_id"""


@router.get("/articles")
def articles(q: str = "", country: str = "", category: str = "", source_id: Optional[int] = None,
             processing_status: str = "", moderation_status: str = "", date_from: Optional[dt.date] = None,
             date_to: Optional[dt.date] = None, pg=Depends(paging)):
    waiting = moderation_status == "waiting"
    if waiting:
        moderation_status = ""
    where, p = filters([
        ("a.title ILIKE %(q)s", "q", like(q) if q else ""),
        ("EXISTS (SELECT 1 FROM article_countries x WHERE x.article_id=a.id AND x.country_id=%(country)s)", "country",
         country_ids([country], False)[0] if country else None),
        ("a.category_id=(SELECT id FROM categories WHERE slug=%(cat)s)", "cat", category),
        ("a.source_id=%(sid)s", "sid", source_id),
        ("a.processing_status=%(ps)s", "ps", processing_status),
        ("a.moderation_status=%(ms)s", "ms", moderation_status),
        ("a.published_at >= %(df)s", "df", date_from),
        ("a.published_at < %(dt)s", "dt", min(date_to, dt.date.max - dt.timedelta(days=1)) + dt.timedelta(days=1) if date_to else None)])
    if waiting:
        where += (" AND a.moderation_status='published' AND a.duplicate_of IS NULL AND a.collected_at > now() - " + WINDOW)
    return listing(ARTICLE_SELECT, "articles a", where + " AND a.deleted_at IS NULL", p, "a.published_at DESC, a.id DESC", pg)


@router.get("/articles/{article_id}")
def article_detail(article_id: int):
    a = db.one(ARTICLE_SELECT + " WHERE a.id=%s AND a.deleted_at IS NULL", (article_id,))
    if not a:
        raise HTTPException(404, "Article not found")
    a["summary"] = db.val("SELECT summary FROM articles WHERE id=%s", (article_id,))
    a["duplicates"] = db.q("""SELECT id,title,publisher_name,url,similarity FROM articles
                              WHERE duplicate_of=%s AND deleted_at IS NULL""", (article_id,))
    return a


class ArticlePatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: Optional[str] = Field(None, min_length=1, max_length=300)
    summary: Optional[str] = Field(None, max_length=800)
    language: Optional[str] = Field(None, pattern="^[a-z]{2,3}$")
    category_id: Optional[int] = None
    moderation_status: Optional[Literal["published", "reviewed", "hidden", "invalid"]] = None
    news_countries: Optional[list[str]] = Field(None, max_length=20)
    duplicate_of: Optional[int] = None  # send null to unmark


@router.patch("/articles/{article_id}")
def patch_article(article_id: int, body: ArticlePatch, admin=Depends(admin_user)):
    old = get_or_404("articles", article_id)
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(422, "Nothing to change")
    ids = country_ids(data["news_countries"], False) if data.get("news_countries") is not None else None
    if data.get("category_id") is not None and not db.one("SELECT 1 FROM categories WHERE id=%s", (data["category_id"],)):
        raise HTTPException(422, "Unknown category")
    target = data.get("duplicate_of")
    if target is not None:
        other = db.one("SELECT duplicate_of,deleted_at FROM articles WHERE id=%s", (target,))
        if target == article_id or not other or other["duplicate_of"] or other["deleted_at"]:
            raise HTTPException(422, "Duplicate target must be a different, original article")
    with db.tx() as c:
        for col in ("title", "summary", "language", "moderation_status"):  # fixed column names
            if data.get(col) is not None:
                c.execute(f"UPDATE articles SET {col}=%s WHERE id=%s", (data[col], article_id))
        if data.get("category_id") is not None:
            c.execute("""UPDATE articles SET category_id=%s, category_method='manual',
                processing_status=CASE WHEN duplicate_of IS NULL THEN 'processed' ELSE processing_status END
                WHERE id=%s""", (data["category_id"], article_id))
        if ids is not None:
            c.execute("DELETE FROM article_countries WHERE article_id=%s", (article_id,))
            for n, cid in enumerate(ids):
                c.execute("INSERT INTO article_countries VALUES (%s,%s,'manual',%s)", (article_id, cid, len(ids) - n))
            c.execute("UPDATE articles SET news_country_id=%s WHERE id=%s", (ids[0] if ids else None, article_id))
        if "duplicate_of" in data:
            if target is None:
                c.execute("""UPDATE articles SET duplicate_of=NULL,
                    processing_status=CASE WHEN category_id IS NULL THEN 'unclassified' ELSE 'processed' END
                    WHERE id=%s AND duplicate_of IS NOT NULL""", (article_id,))
            else:
                c.execute("UPDATE articles SET duplicate_of=%s WHERE duplicate_of=%s", (target, article_id))
                c.execute("UPDATE articles SET duplicate_of=%s, processing_status='duplicate' WHERE id=%s",
                          (target, article_id))
        before = {k: old.get(k) for k in data if k in old}
        audit(admin, "article.update", "article", article_id, {"before": before, "after": data}, c)
    return article_detail(article_id)


@router.delete("/articles/{article_id}", status_code=204)
def delete_article(article_id: int, admin=Depends(admin_user)):
    old = get_or_404("articles", article_id)
    with db.tx() as c:
        # Soft delete: the URL stays on record so the next collection does not bring it back.
        c.execute("UPDATE articles SET deleted_at=now() WHERE id=%s", (article_id,))
        heir = c.execute("""SELECT id FROM articles WHERE duplicate_of=%s AND deleted_at IS NULL
                            ORDER BY published_at, id LIMIT 1""", (article_id,)).fetchone()
        if heir:
            c.execute("""UPDATE articles SET duplicate_of=NULL,
                processing_status='unclassified' WHERE id=%s""", (heir["id"],))
            c.execute("""UPDATE articles h SET category_id=o.category_id, category_method=o.category_method,
                processing_status=CASE WHEN o.category_id IS NULL THEN 'unclassified' ELSE 'processed' END
                FROM articles o WHERE h.id=%s AND o.id=%s""", (heir["id"], article_id))
            c.execute("UPDATE articles SET duplicate_of=%s WHERE duplicate_of=%s", (heir["id"], article_id))
            if old["moderation_status"] in ("hidden", "invalid"):  # the admin had already taken the story down
                c.execute("UPDATE articles SET moderation_status=%s WHERE id=%s", (old["moderation_status"], heir["id"]))
        audit(admin, "article.delete", "article", article_id, {"title": old["title"], "url": old["url"]}, c)
    return Response(status_code=204)


@router.post("/articles/{article_id}/reprocess", status_code=202)
def reprocess(article_id: int, admin=Depends(admin_user)):
    a = get_or_404("articles", article_id)
    if a["processing_status"] not in ("failed", "unclassified", "pending"):
        raise HTTPException(409, "Only pending, failed or unclassified articles can be reprocessed")
    job = enqueue("process_article", {"article_id": article_id}, admin["id"])
    audit(admin, "article.reprocess", "article", article_id)
    wake()
    return {"job_id": job}


# ---- sources
class SourceIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=120)
    rss_url: str = Field(max_length=1000)
    website_url: str = Field(max_length=1000)
    country: str = Field(min_length=2, max_length=2)
    language: str = Field("en", pattern="^[a-z]{2,3}$")
    category_id: Optional[int] = None
    is_active: bool = False
    is_domestic: bool = False


class SourcePatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    rss_url: Optional[str] = Field(None, max_length=1000)
    website_url: Optional[str] = Field(None, max_length=1000)
    country: Optional[str] = Field(None, min_length=2, max_length=2)
    language: Optional[str] = Field(None, pattern="^[a-z]{2,3}$")
    category_id: Optional[int] = None
    is_active: Optional[bool] = None
    is_domestic: Optional[bool] = None


def clean_urls(data):
    for key in ("rss_url", "website_url"):
        if data.get(key):
            data[key] = data[key].strip()
            if not data[key].lower().startswith(("http://", "https://")):
                raise HTTPException(422, f"{key} must be an http(s) URL")
    if data.get("rss_url"):
        try:
            net.check_url(data["rss_url"])
        except ValueError as e:
            raise HTTPException(422, str(e))
        if db.one("SELECT 1 FROM news_sources WHERE lower(rtrim(rss_url,'/'))=lower(rtrim(%s,'/')) AND id<>%s",
                  (data["rss_url"], data.get("_id", 0))):
            raise HTTPException(409, "A source with this feed URL already exists")


def require_working_feed(url):
    try:
        result = call("collector", "test_feed", url=url, timeout=60)
    except RPCError as e:
        raise HTTPException(503, f"Cannot validate the feed: {e}")
    if not result["ok"]:
        raise HTTPException(422, f"Feed validation failed, so the source was not activated: {result['error']}")


@router.get("/sources")
def sources(q: str = "", country: str = "", active: Literal["", "true", "false"] = "", pg=Depends(paging)):
    where, p = filters([("(s.name ILIKE %(q)s OR s.rss_url ILIKE %(q)s)", "q", like(q) if q else ""),
                        ("s.source_country_id=%(c)s", "c", country_ids([country], False)[0] if country else None),
                        ("s.is_active=%(a)s::boolean", "a", active)])
    return listing("""SELECT s.*, k.iso2_code AS country, k.name AS country_name, k.flag_emoji AS flag,
        cat.name AS category,
        (SELECT round(100.0*count(*) FILTER (WHERE f.ok)/NULLIF(count(*),0))::int FROM
           (SELECT ok FROM source_fetches WHERE source_id=s.id ORDER BY id DESC LIMIT 20) f) AS availability,
        (SELECT count(*) FROM articles a WHERE a.source_id=s.id AND a.deleted_at IS NULL) AS article_count
        FROM news_sources s JOIN countries k ON k.id=s.source_country_id
        LEFT JOIN categories cat ON cat.id=s.category_id""", "news_sources s", where, p, "s.name, s.id", pg)


@router.post("/sources", status_code=201)
def add_source(body: SourceIn, admin=Depends(admin_user)):
    data = body.model_dump()
    clean_urls(data)
    cid = country_ids([data.pop("country")], False)[0]
    if data["is_active"]:
        require_working_feed(data["rss_url"])
    try:
        sid = db.val("""INSERT INTO news_sources(name,rss_url,website_url,source_country_id,language,category_id,
            is_active,is_domestic) VALUES (%(name)s,%(rss_url)s,%(website_url)s,%(cid)s,%(language)s,%(category_id)s,
            %(is_active)s,%(is_domestic)s) RETURNING id""", {**data, "cid": cid})
    except errors.UniqueViolation:
        raise HTTPException(409, "A source with this feed URL already exists")
    except errors.ForeignKeyViolation:
        raise HTTPException(422, "Unknown category")
    audit(admin, "source.create", "source", sid, data)
    return get_or_404("news_sources", sid)


@router.patch("/sources/{source_id}")
def patch_source(source_id: int, body: SourcePatch, admin=Depends(admin_user)):
    old = get_or_404("news_sources", source_id)
    data = body.model_dump(exclude_unset=True)
    data = {k: v for k, v in data.items() if v is not None or k == "category_id"}
    if not data:
        raise HTTPException(422, "Nothing to change")
    clean_urls({**data, "_id": source_id})
    changes = dict(data)
    if "country" in changes:
        changes["source_country_id"] = country_ids([changes.pop("country")], False)[0]
    url = changes.get("rss_url", old["rss_url"])
    if changes.get("is_active", old["is_active"]) and (not old["is_active"] or url != old["rss_url"]):
        require_working_feed(url)
    allowed = ("name", "rss_url", "website_url", "source_country_id", "language", "category_id", "is_active", "is_domestic")
    try:
        with db.tx() as c:
            for col in allowed:
                if col in changes:
                    c.execute(f"UPDATE news_sources SET {col}=%s WHERE id=%s", (changes[col], source_id))
            audit(admin, "source.update", "source", source_id, data, c)
    except errors.ForeignKeyViolation:
        raise HTTPException(422, "Unknown category")
    return get_or_404("news_sources", source_id)


@router.delete("/sources/{source_id}", status_code=204)
def delete_source(source_id: int, admin=Depends(admin_user)):
    old = get_or_404("news_sources", source_id)
    with db.tx() as c:
        c.execute("DELETE FROM news_sources WHERE id=%s", (source_id,))  # collected articles are kept
        audit(admin, "source.delete", "source", source_id, {"name": old["name"], "rss_url": old["rss_url"]}, c)
    return Response(status_code=204)


@router.post("/sources/{source_id}/test")
def test_source(source_id: int, admin=Depends(admin_user)):
    s = get_or_404("news_sources", source_id)
    try:
        result = call("collector", "test_feed", url=s["rss_url"], timeout=60)
    except RPCError as e:
        raise HTTPException(503, str(e))
    db.q("UPDATE news_sources SET last_error=%s WHERE id=%s", (result.get("error"), source_id))
    audit(admin, "source.test", "source", source_id, {"ok": result["ok"]})
    return result


@router.post("/sources/{source_id}/collect", status_code=202)
def collect_now(source_id: int, admin=Depends(admin_user)):
    s = get_or_404("news_sources", source_id)
    if not s["is_active"]:
        raise HTTPException(409, "Activate the source before collecting from it")
    job = enqueue("collect_source", {"source_id": source_id}, admin["id"])
    audit(admin, "source.collect", "source", source_id, {"job_id": job})
    wake()
    return {"job_id": job}


# ---- countries
@router.get("/countries")
def admin_countries(q: str = "", with_sources: bool = False, pg=Depends(paging)):
    where, p = filters([("(c.name ILIKE %(q)s OR c.iso2_code ILIKE %(q)s)", "q", like(q) if q else "")])
    if with_sources:
        where += " AND EXISTS (SELECT 1 FROM news_sources s WHERE s.source_country_id=c.id)"
    return listing("""SELECT c.id,c.name,c.iso2_code,c.iso3_code,c.flag_emoji,c.is_active,
        (SELECT count(*) FROM news_sources s WHERE s.source_country_id=c.id) AS sources,
        (SELECT count(*) FROM news_sources s WHERE s.source_country_id=c.id AND s.is_active) AS active_sources,
        (SELECT count(*) FROM news_sources s WHERE s.source_country_id=c.id AND s.is_active AND s.consecutive_failures>0) AS failing_sources,
        (SELECT max(last_success_at) FROM news_sources s WHERE s.source_country_id=c.id) AS last_success_at,
        (SELECT count(*) FROM articles a WHERE a.source_country_id=c.id AND a.deleted_at IS NULL) AS published_from,
        (SELECT count(*) FROM article_countries x JOIN articles a ON a.id=x.article_id
           WHERE x.country_id=c.id AND a.deleted_at IS NULL) AS stories_about,
        (SELECT count(*) FROM user_countries u WHERE u.country_id=c.id) AS followers
        FROM countries c""", "countries c", where, p, "active_sources DESC, c.name", pg)


class CountryPatch(BaseModel):
    is_active: bool


@router.patch("/countries/{country_id}")
def patch_country(country_id: int, body: CountryPatch, admin=Depends(admin_user)):
    get_or_404("countries", country_id)
    db.q("UPDATE countries SET is_active=%s WHERE id=%s", (body.is_active, country_id))
    audit(admin, "country.update", "country", country_id, {"is_active": body.is_active})
    return get_or_404("countries", country_id)


# ---- machine learning
@router.get("/ml/statistics")
def ml_statistics():
    hist = lambda col: db.q(f"""SELECT b/10.0 AS bucket,
        (SELECT count(*) FROM articles WHERE {col} IS NOT NULL AND LEAST(floor({col}*10),9)=b) AS count
        FROM generate_series(0,9) b ORDER BY b""")
    return {
        "duplicates": {"threshold": db.setting("duplicate_threshold"),
                       "total": db.val("SELECT count(*) FROM articles WHERE duplicate_of IS NOT NULL"),
                       "similarity_histogram": hist("similarity"),
                       "recent": db.q("""SELECT d.id,d.title,d.publisher_name,d.similarity,o.id AS original_id,
                            o.title AS original_title,o.publisher_name AS original_publisher FROM articles d
                            JOIN articles o ON o.id=d.duplicate_of WHERE d.deleted_at IS NULL ORDER BY d.id DESC LIMIT 15""")},
        "classification": {
            "status": db.q("SELECT processing_status AS name,count(*) AS count FROM articles GROUP BY 1 ORDER BY 2 DESC"),
            "method": db.q("SELECT category_method AS name,count(*) AS count FROM articles GROUP BY 1 ORDER BY 2 DESC"),
            "avg_confidence": db.val("SELECT round(avg(category_confidence)::numeric,4)::float FROM articles"),
            "confidence_histogram": hist("category_confidence")},
        "models": db.q("SELECT * FROM ml_models ORDER BY trained_at DESC"),
        "review_count": db.val("""SELECT count(*) FROM articles WHERE processing_status IN ('failed','unclassified')
                                  AND deleted_at IS NULL"""),
        "recommendations": rec_metrics()}


@router.post("/ml/retrain", status_code=202)
def retrain(admin=Depends(admin_user)):
    if db.one("SELECT 1 FROM jobs WHERE type='retrain_model' AND status IN ('queued','running')"):
        raise HTTPException(409, "A retraining job is already in progress")
    job = enqueue("retrain_model", {}, admin["id"])
    audit(admin, "ml.retrain", "job", job)
    wake()
    return {"job_id": job}


@router.post("/ml/models/{model_id}/activate")
def activate_model(model_id: int, admin=Depends(admin_user)):
    m = get_or_404("ml_models", model_id)
    with db.tx() as c:
        c.execute("UPDATE ml_models SET status='retired' WHERE status='active'")
        c.execute("UPDATE ml_models SET status='active' WHERE id=%s", (model_id,))
        audit(admin, "ml.activate", "ml_model", model_id, {"version": m["version"]}, c)
    return get_or_404("ml_models", model_id)


# ---- analytics
@router.get("/analytics")
def analytics():
    read = """FROM article_events e JOIN articles a ON a.id=e.article_id
              WHERE e.event IN ('click','read') AND e.created_at > now()-interval '30 days'"""
    return {
        "registrations": series("users", "created_at"),
        "collection_daily": series("articles", "collected_at"),
        "collection_weekly": db.q("""SELECT to_char(w,'YYYY-MM-DD') AS date, count(a.id) AS count
            FROM generate_series(date_trunc('week',now())-interval '11 weeks', date_trunc('week',now()), '1 week') w
            LEFT JOIN articles a ON a.collected_at >= w AND a.collected_at < w + interval '1 week' GROUP BY w ORDER BY w"""),
        "most_read": db.q(f"""SELECT a.id,a.title,a.publisher_name, count(*) FILTER (WHERE e.event='click') AS opens,
            COALESCE(sum(e.duration_seconds),0) AS seconds {read} GROUP BY a.id ORDER BY opens DESC, seconds DESC LIMIT 10"""),
        "categories": db.q(f"""SELECT COALESCE(c.name,'Unclassified') AS name, count(*) AS count
            FROM article_events e JOIN articles a ON a.id=e.article_id LEFT JOIN categories c ON c.id=a.category_id
            WHERE e.event='click' AND e.created_at > now()-interval '30 days' GROUP BY c.name ORDER BY 2 DESC"""),
        "countries": db.q("""SELECT c.name,c.flag_emoji AS flag,count(*) AS count FROM article_events e
            JOIN article_countries x ON x.article_id=e.article_id JOIN countries c ON c.id=x.country_id
            WHERE e.event='click' AND e.created_at > now()-interval '30 days' GROUP BY c.id ORDER BY 3 DESC LIMIT 10"""),
        "sources": db.q(f"""SELECT a.publisher_name AS name, count(*) AS count {read} AND e.event='click'
            GROUP BY 1 ORDER BY 2 DESC LIMIT 10"""),
        "ctr_daily": db.q("""SELECT to_char(shown_on,'YYYY-MM-DD') AS date, count(*) AS impressions,
            count(clicked_at) AS clicks FROM recommendation_impressions WHERE shown_on > current_date-30
            GROUP BY shown_on ORDER BY shown_on"""),
        "country_preferences": db.q("""SELECT c.name,c.flag_emoji AS flag,count(*) AS count FROM user_countries u
            JOIN countries c ON c.id=u.country_id GROUP BY c.id ORDER BY 3 DESC, 1 LIMIT 15"""),
        "category_preferences": db.q("""SELECT c.name,count(*) AS count FROM user_categories u
            JOIN categories c ON c.id=u.category_id GROUP BY c.name ORDER BY 2 DESC, 1"""),
        "recommendations": rec_metrics()}


# ---- monitoring
@router.get("/services/health")
def health():
    out = [{"name": "gateway", "status": "ok", "latency_ms": 0}]
    start = time.perf_counter()
    db.q("SELECT 1")
    out.append({"name": "database", "status": "ok", "latency_ms": round((time.perf_counter() - start) * 1000, 1)})
    rpc_ok = True
    for name in ("collector", "dedup", "classifier", "recommender"):
        start = time.perf_counter()
        try:
            h = call(name, "health", timeout=4)
            out.append({**h, "name": name, "latency_ms": round((time.perf_counter() - start) * 1000, 1)})
        except RPCError as e:
            rpc_ok = False
            out.append({"name": name, "status": "down", "detail": str(e)})
    return {"services": out, "json_rpc": "ok" if rpc_ok else "degraded",
            "errors": db.q("SELECT * FROM error_logs ORDER BY id DESC LIMIT 50")}


@router.get("/jobs")
def jobs(status: str = "", type: str = "", pg=Depends(paging)):
    where, p = filters([("j.status=%(s)s", "s", status), ("j.type=%(t)s", "t", type)])
    return listing("""SELECT j.*, (SELECT s.name FROM news_sources s WHERE s.id=(j.payload->>'source_id')::int)
        AS source_name FROM jobs j""", "jobs j", where, p, "j.id DESC", pg)


@router.post("/jobs", status_code=202)
def start_collection(admin=Depends(admin_user)):
    job = enqueue("collect_all", {}, admin["id"])
    audit(admin, "job.collect_all", "job", job)
    wake()
    return {"job_id": job}


@router.post("/jobs/{job_id}/retry", status_code=202)
def retry(job_id: int, admin=Depends(admin_user)):
    old = get_or_404("jobs", job_id)
    if old["status"] != "failed":
        raise HTTPException(409, "Only failed jobs can be retried")
    job = enqueue(old["type"], old["payload"], admin["id"], retry_of=job_id)
    audit(admin, "job.retry", "job", job_id, {"new_job_id": job})
    wake()
    return {"job_id": job}


# ---- audit and settings
@router.get("/audit-logs")
def audit_logs(q: str = "", action: str = "", pg=Depends(paging)):
    where, p = filters([("(l.action ILIKE %(q)s OR u.email ILIKE %(q)s OR l.entity_type ILIKE %(q)s OR l.entity_id ILIKE %(q)s "
                         "OR l.details::text ILIKE %(q)s)", "q", like(q) if q else ""),
                        ("l.action=%(a)s", "a", action)])
    frm = "audit_logs l LEFT JOIN users u ON u.id=l.admin_id"
    return listing(f"SELECT l.*, u.email AS admin_email FROM {frm}", frm, where, p, "l.id DESC", pg)


class Settings(BaseModel):
    """Only these non-secret operational values are configurable; secrets stay in environment variables."""
    duplicate_threshold: Optional[float] = Field(None, ge=0.2, le=0.95)
    duplicate_window_hours: Optional[int] = Field(None, ge=1, le=336)
    collect_interval_minutes: Optional[int] = Field(None, ge=0, le=1440)
    classification_min_confidence: Optional[float] = Field(None, ge=0, le=1)
    max_items_per_feed: Optional[int] = Field(None, ge=1, le=200)
    review_window_minutes: Optional[int] = Field(None, ge=0, le=1440)
    digest_hour_utc: Optional[int] = Field(None, ge=0, le=23)
    retention_days: Optional[int] = Field(None, ge=0, le=365)


@router.get("/settings")
def get_settings():
    return {r["key"]: r["value"] for r in db.q("SELECT key,value FROM settings")}


@router.put("/settings")
def put_settings(body: Settings, admin=Depends(admin_user)):
    data = body.model_dump(exclude_none=True)
    before = get_settings()
    for k, v in data.items():
        db.q("UPDATE settings SET value=%s, updated_at=now() WHERE key=%s", (Jsonb(v), k))
    audit(admin, "settings.update", "settings", None, {"before": {k: before[k] for k in data}, "after": data})
    return get_settings()
