"""Countries, preferences, news and recommendations."""
import datetime as dt
import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from common import db
from common.rpc import RPCError, call
from common.visibility import VISIBLE, released

from .auth import public_user
from .deps import current_user, like, optional_user, paged, paging

router = APIRouter(prefix="/api")

CARD = f"""SELECT a.id,a.title,a.summary,a.url,a.image_url,a.language,a.published_at,a.publisher_name,
  c.name AS category, c.slug AS category_slug,
  json_build_object('code',sc.iso2_code,'name',sc.name,'flag',sc.flag_emoji,'slug',sc.slug) AS source_country,
  COALESCE((SELECT json_agg(json_build_object('code',k.iso2_code,'name',k.name,'flag',k.flag_emoji,'slug',k.slug,
              'method',x.method) ORDER BY x.score DESC, k.name)
     FROM article_countries x JOIN countries k ON k.id=x.country_id WHERE x.article_id=a.id AND k.is_active),'[]') AS news_countries,
  (SELECT count(*) FROM articles d WHERE d.duplicate_of=a.id AND d.deleted_at IS NULL AND {released('d')}) AS duplicate_count
FROM articles a JOIN countries sc ON sc.id=a.source_country_id LEFT JOIN categories c ON c.id=a.category_id """

ABOUT = "EXISTS (SELECT 1 FROM article_countries x WHERE x.article_id=a.id AND x.country_id=ANY(%(countries)s))"


def cards_by_ids(ids):
    if not ids:
        return []
    rows = {r["id"]: r for r in db.q(CARD + f"WHERE a.id=ANY(%s) AND {VISIBLE}", (ids,))}
    return [rows[i] for i in ids if i in rows]


def search_news(pg, countries=None, category=None, q=None, sort="newest", publisher_country=None,
                date_from=None, date_to=None, languages=None):
    where, p = [VISIBLE], {"limit": pg["limit"], "offset": pg["offset"]}
    if countries is not None:
        where.append(ABOUT)
        p["countries"] = countries
    if languages:
        where.append("a.language=ANY(%(languages)s)")
        p["languages"] = languages
    if publisher_country:
        where.append("a.source_country_id=%(pc)s")
        p["pc"] = publisher_country
    if category:
        where.append("a.category_id=(SELECT id FROM categories WHERE slug=%(category)s)")
        p["category"] = category
    if q:
        where.append("(a.search @@ websearch_to_tsquery('simple',%(q)s) OR a.title ILIKE %(like)s)")
        p.update(q=q, like=like(q))
    if date_from:
        where.append("a.published_at >= %(df)s")
        p["df"] = date_from
    if date_to:
        where.append("a.published_at < %(dt)s")
        p["dt"] = min(date_to, dt.date.max - dt.timedelta(days=1)) + dt.timedelta(days=1)
    w = " WHERE " + " AND ".join(where)
    order = "ASC" if sort == "oldest" else "DESC"
    total = db.val("SELECT count(*) FROM articles a" + w, p)
    rows = db.q(CARD + w + f" ORDER BY a.published_at {order}, a.id {order} LIMIT %(limit)s OFFSET %(offset)s", p)
    return paged(rows, total, pg)


def country_ids(codes, active_only=True):
    """Validate ISO-2 codes against the countries table."""
    codes = list(dict.fromkeys(c.strip().upper() for c in codes if c.strip()))
    rows = db.q("SELECT id,iso2_code FROM countries WHERE iso2_code=ANY(%s)" + (" AND is_active" if active_only else ""),
                (codes,))
    found = {r["iso2_code"]: r["id"] for r in rows}
    unknown = [c for c in codes if c not in found]
    if unknown:
        raise HTTPException(422, f"Unknown or unavailable country code(s): {', '.join(unknown)}")
    return [found[c] for c in codes]


def my_countries(user_id):
    return db.q("""SELECT c.id,c.name,c.iso2_code AS code,c.slug,c.flag_emoji AS flag FROM user_countries u
                   JOIN countries c ON c.id=u.country_id WHERE u.user_id=%s AND c.is_active ORDER BY u.id""", (user_id,))


@router.get("/countries")
def countries(q: str = ""):
    return db.q(f"""SELECT c.name,c.iso2_code AS code,c.iso3_code AS code3,c.slug,c.flag_emoji AS flag,
        (SELECT count(*) FROM news_sources s WHERE s.source_country_id=c.id AND s.is_active) AS source_count,
        (SELECT count(*) FROM article_countries x JOIN articles a ON a.id=x.article_id
           WHERE x.country_id=c.id AND {VISIBLE}) AS article_count
      FROM countries c WHERE c.is_active AND (%(q)s='' OR c.name ILIKE %(like)s OR c.iso2_code ILIKE %(q)s
           OR c.iso3_code ILIKE %(q)s OR c.slug ILIKE %(like)s) ORDER BY c.name""", {"q": q, "like": like(q)})


@router.get("/categories")
def categories():
    return db.q("SELECT id,name,slug FROM categories ORDER BY id")


@router.get("/publishers")
def publishers():
    return db.q("""SELECT DISTINCT s.name, c.flag_emoji AS flag, c.iso2_code AS country FROM news_sources s
                   JOIN countries c ON c.id=s.source_country_id WHERE s.is_active ORDER BY s.name""")


class CountryList(BaseModel):
    countries: list[str] = Field(max_length=260)


class CountryAdd(BaseModel):
    country: str = Field(min_length=2, max_length=2)


@router.get("/users/me/countries")
def get_mine(user=Depends(current_user)):
    return my_countries(user["id"])


@router.put("/users/me/countries")
def put_mine(body: CountryList, user=Depends(current_user)):
    ids = country_ids(body.countries)
    with db.tx() as c:
        c.execute("SELECT 1 FROM users WHERE id=%s FOR NO KEY UPDATE", (user["id"],))
        c.execute("DELETE FROM user_countries WHERE user_id=%s AND NOT (country_id=ANY(%s))", (user["id"], ids))
        for cid in ids:
            c.execute("INSERT INTO user_countries(user_id,country_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                      (user["id"], cid))
    return my_countries(user["id"])


@router.post("/users/me/countries", status_code=201)
def add_mine(body: CountryAdd, user=Depends(current_user)):
    cid = country_ids([body.country])[0]
    db.q("INSERT INTO user_countries(user_id,country_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (user["id"], cid))
    return my_countries(user["id"])


@router.delete("/users/me/countries/{code}")
def remove_mine(code: str, user=Depends(current_user)):
    cid = country_ids([code], active_only=False)[0]
    db.q("DELETE FROM user_countries WHERE user_id=%s AND country_id=%s", (user["id"], cid))
    return my_countries(user["id"])


class Preferences(BaseModel):
    categories: Optional[list[str]] = Field(None, max_length=50)
    publishers: Optional[list[str]] = Field(None, max_length=200)
    intl_discovery: Optional[bool] = None
    newspaper_view: Optional[bool] = None
    onboarded: Optional[bool] = None
    digest: Optional[bool] = None
    languages: Optional[list[str]] = Field(None, max_length=20)


def preferences(user_id):
    user = db.one("SELECT * FROM users WHERE id=%s", (user_id,))
    return {"user": public_user(user),
            "categories": [r["slug"] for r in db.q("""SELECT c.slug FROM user_categories u
                JOIN categories c ON c.id=u.category_id WHERE u.user_id=%s ORDER BY c.id""", (user_id,))],
            "publishers": [r["publisher"] for r in db.q("SELECT publisher FROM user_publishers WHERE user_id=%s",
                                                        (user_id,))]}


@router.get("/users/me/preferences")
def get_prefs(user=Depends(current_user)):
    return preferences(user["id"])


@router.put("/users/me/preferences")
def put_prefs(body: Preferences, user=Depends(current_user)):
    uid = user["id"]
    if body.categories and set(body.categories) - {r["slug"] for r in db.q("SELECT slug FROM categories")}:
        raise HTTPException(422, "Unknown category")
    if body.languages and any(not re.fullmatch("[a-z]{2,3}", x) for x in body.languages):
        raise HTTPException(422, "Unknown language code")
    with db.tx() as c:
        # Two quick saves from the same person run one after the other instead of colliding.
        c.execute("SELECT 1 FROM users WHERE id=%s FOR NO KEY UPDATE", (uid,))
        if body.categories is not None:
            c.execute("DELETE FROM user_categories WHERE user_id=%s", (uid,))
            c.execute("INSERT INTO user_categories SELECT %s,id FROM categories WHERE slug=ANY(%s)", (uid, body.categories))
        if body.publishers is not None:
            c.execute("DELETE FROM user_publishers WHERE user_id=%s", (uid,))
            c.execute("""INSERT INTO user_publishers SELECT DISTINCT %s::int,name FROM news_sources
                         WHERE name=ANY(%s)""", (uid, body.publishers))
        for field in ("intl_discovery", "newspaper_view", "onboarded", "digest", "languages"):  # fixed column names
            value = getattr(body, field)
            if value is not None:
                c.execute(f"UPDATE users SET {field}=%s WHERE id=%s", (value, uid))
    return preferences(uid)


@router.get("/news")
def news(countries: str = "", category: str = "", q: str = "", sort: Literal["newest", "oldest"] = "newest",
         date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None, pg=Depends(paging),
         language: str = "", user=Depends(optional_user)):
    ids = country_ids(countries.split(",")) if countries.strip() else None
    return search_news(pg, countries=ids, category=category, q=q[:200], sort=sort, date_from=date_from, date_to=date_to,
                       languages=[language] if language else (user and user["languages"]))


def country_news(country, pg, category=None, sort="newest", q=None, languages=None):
    result = search_news(pg, countries=[country["id"]], category=category, sort=sort, q=q, languages=languages)
    result.update(fallback=None, message=None)
    if result["total"] == 0 and not q:
        alt = search_news(pg, publisher_country=country["id"], category=category, sort=sort, languages=languages)
        if alt["total"]:
            result.update(alt, fallback="publisher_country",
                          message=f"We have no stories about {country['name']} yet. These come from publishers "
                                  f"based in {country['name']} and may be about other places.")
        else:
            result["message"] = f"No articles are currently available for {country['name']}."
    return result


@router.get("/news/country/{slug}")
def news_by_country(slug: str, category: str = "", q: str = "", sort: Literal["newest", "oldest"] = "newest",
                    pg=Depends(paging), user=Depends(optional_user)):
    c = db.one("SELECT id,name,iso2_code AS code,slug,flag_emoji AS flag FROM countries WHERE slug=%s AND is_active",
               (slug,))
    if not c:
        raise HTTPException(404, "Country not found")
    result = country_news(c, pg, category, sort, q[:200], user and user["languages"])
    result["country"] = c
    result["sources"] = db.q("""SELECT name,website_url,language,last_success_at, (consecutive_failures=0) AS healthy
        FROM news_sources WHERE source_country_id=%s AND is_active ORDER BY name""", (c["id"],))
    return result


@router.get("/news/trending")
def trending(user=Depends(current_user)):
    ids = [c["id"] for c in my_countries(user["id"])]
    try:
        return cards_by_ids([r["id"] for r in call("recommender", "trending", country_ids=ids)])
    except RPCError as e:
        raise HTTPException(503, str(e))


@router.get("/news/home")
def home(category: str = "", user=Depends(current_user)):
    selected = my_countries(user["id"])
    ids = [c["id"] for c in selected]
    six = paging(1, 6)
    languages = user["languages"]
    sections = []
    if ids:
        pool = search_news(paging(1, 60), countries=ids, category=category, languages=languages)["items"]
        # Top headlines: newest first, but take countries in turn so one cannot fill the page.
        codes = {c["code"] for c in selected}
        queues = {code: [] for code in codes}
        for a in pool:
            code = next((k["code"] for k in a["news_countries"] if k["code"] in codes), None)
            if code:
                queues[code].append(a)
        top = []
        while len(top) < 7 and any(queues.values()):
            heads = sorted((v[0] for v in queues.values() if v), key=lambda a: a["published_at"], reverse=True)
            for a in heads:
                next(v for v in queues.values() if v and v[0] is a).pop(0)
                top.append(a)
        sections.append({"key": "top", "title": "Top Headlines: All Selected Countries", "articles": top[:7]})
        for c in selected:
            r = country_news(c, six, category, languages=languages)
            sections.append({"key": c["code"], "title": f"{c['name']} News", "country": c, "articles": r["items"],
                             "fallback": r["fallback"], "message": r["message"]})
        cross = [a for a in pool if len(a["news_countries"]) > 1 or
                 any(k["code"] != a["source_country"]["code"] for k in a["news_countries"])]
        sections.append({"key": "international", "title": "International News", "articles": cross[:6]})
        try:
            trend = cards_by_ids([r["id"] for r in call("recommender", "trending", country_ids=ids)])
        except RPCError:
            trend = []
        sections.append({"key": "trending", "title": "Trending Across Selected Countries", "articles": trend})
    if user["intl_discovery"]:
        world = search_news(paging(1, 40), category=category, languages=languages)["items"]
        codes = {c["code"] for c in selected}
        sections.append({"key": "discovery", "title": "Beyond Your Countries", "articles":
                         [a for a in world if not codes & {k["code"] for k in a["news_countries"]}][:6]})
    return {"countries": selected, "sections": sections}


@router.get("/languages")
def languages():
    return [r["language"] for r in db.q("""SELECT language FROM news_sources WHERE is_active
                                           UNION SELECT language FROM articles WHERE deleted_at IS NULL ORDER BY 1""")]


@router.get("/compare")
def compare_list(pg=Depends(paging), user=Depends(optional_user)):
    """Stories that publishers in more than one country have reported."""
    where = f"""{VISIBLE} AND EXISTS (SELECT 1 FROM articles d JOIN countries dc ON dc.id=d.source_country_id
        WHERE d.duplicate_of=a.id AND d.deleted_at IS NULL AND {released('d')}
          AND dc.is_active AND d.source_country_id<>a.source_country_id)"""
    p = {"limit": pg["limit"], "offset": pg["offset"]}
    if user and user["languages"]:
        where += " AND a.language=ANY(%(langs)s)"
        p["langs"] = user["languages"]
    total = db.val(f"SELECT count(*) FROM articles a WHERE {where}", p)
    rows = db.q(CARD + f"WHERE {where} ORDER BY a.published_at DESC LIMIT %(limit)s OFFSET %(offset)s", p)
    return paged(rows, total, pg)


@router.get("/news/{article_id}/coverage")
def coverage(article_id: int):
    row = db.one("SELECT duplicate_of FROM articles WHERE id=%s", (article_id,))
    target = (row and row["duplicate_of"]) or article_id
    found = cards_by_ids([target])
    if not found:
        raise HTTPException(404, "Article not found")
    same = db.q(CARD + f"""WHERE a.duplicate_of=%s AND a.deleted_at IS NULL AND sc.is_active
        AND {released('a')} ORDER BY a.published_at""", (target,))
    try:
        related = cards_by_ids([r["id"] for r in call("dedup", "related", article_id=target)])
    except RPCError:
        related = []
    return {"story": found[0], "same_story": found + same, "related": related}


@router.get("/users/me/bookmarks")
def bookmarks(pg=Depends(paging), user=Depends(current_user)):
    frm = f"bookmarks b JOIN articles a ON a.id=b.article_id WHERE b.user_id=%s AND {VISIBLE}"
    total = db.val(f"SELECT count(*) FROM {frm}", (user["id"],))
    ids = [r["id"] for r in db.q(f"SELECT a.id FROM {frm} ORDER BY b.created_at DESC, a.id DESC LIMIT %s OFFSET %s",
                                  (user["id"], pg["limit"], pg["offset"]))]
    return paged(cards_by_ids(ids), total, pg)


@router.get("/users/me/bookmarks/ids")
def bookmark_ids(user=Depends(current_user)):
    return [r["article_id"] for r in db.q("SELECT article_id FROM bookmarks WHERE user_id=%s", (user["id"],))]


@router.put("/users/me/bookmarks/{article_id}")
def add_bookmark(article_id: int, user=Depends(current_user)):
    if not cards_by_ids([article_id]):
        raise HTTPException(404, "Article not found")
    db.q("INSERT INTO bookmarks(user_id,article_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (user["id"], article_id))
    return {"saved": True}


@router.delete("/users/me/bookmarks/{article_id}")
def remove_bookmark(article_id: int, user=Depends(current_user)):
    db.q("DELETE FROM bookmarks WHERE user_id=%s AND article_id=%s", (user["id"], article_id))
    return {"saved": False}


@router.get("/news/{article_id}")
def article(article_id: int, user=Depends(optional_user)):
    row = db.one("SELECT duplicate_of FROM articles WHERE id=%s", (article_id,))
    target = (row and row["duplicate_of"]) or article_id
    found = cards_by_ids([target])
    if not found:
        raise HTTPException(404, "Article not found")
    a = found[0]
    a["also_reported_by"] = db.q(f"""SELECT d.publisher_name,d.url,d.title,k.flag_emoji AS flag FROM articles d
        JOIN countries k ON k.id=d.source_country_id WHERE d.duplicate_of=%s AND d.deleted_at IS NULL
        AND {released('d')} ORDER BY d.published_at""", (target,))
    return a


class Event(BaseModel):
    event: Literal["click", "read", "outbound"]
    duration_seconds: int = Field(0, ge=0, le=3600)
    from_recommendation: bool = False


@router.post("/news/{article_id}/events", status_code=201)
def record_event(article_id: int, body: Event, user=Depends(current_user)):
    if not cards_by_ids([article_id]):
        raise HTTPException(404, "Article not found")
    db.q("""INSERT INTO article_events(user_id,article_id,event,duration_seconds,from_recommendation)
            VALUES (%s,%s,%s,%s,%s)""",
         (user["id"], article_id, body.event, body.duration_seconds, body.from_recommendation))
    if body.event == "click" and body.from_recommendation:
        db.q("""UPDATE recommendation_impressions SET clicked_at=now() WHERE user_id=%s AND article_id=%s
                AND clicked_at IS NULL""", (user["id"], article_id))
    return {"ok": True}


@router.get("/recommendations")
def recommendations(category: str = "", pg=Depends(paging), user=Depends(current_user)):
    cat = db.val("SELECT id FROM categories WHERE slug=%s", (category,)) if category else None
    try:
        ranked = call("recommender", "recommend", user_id=user["id"], category_id=cat)
    except RPCError:
        ids = [c["id"] for c in my_countries(user["id"])]
        return {**search_news(pg, countries=ids, category=category, languages=user["languages"]), "degraded": True}
    chunk = ranked[pg["offset"]:pg["offset"] + pg["limit"]]
    items = cards_by_ids([r["id"] for r in chunk])
    reasons = {r["id"]: r["reasons"] for r in chunk}
    for a in items:
        a["reasons"] = reasons[a["id"]]
    if items:
        db.q("""INSERT INTO recommendation_impressions(user_id,article_id) SELECT %s, unnest(%s::int[])
                ON CONFLICT DO NOTHING""", (user["id"], [a["id"] for a in items]))
    return {**paged(items, len(ranked), pg), "degraded": False}
