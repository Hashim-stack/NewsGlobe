"""Country-aware recommendations with a diversity re-rank, and cross-publisher trending."""
import math
from collections import defaultdict

from common import db
from common.rpc import Dispatcher
from common.visibility import VISIBLE

rpc = Dispatcher("recommender")

WEIGHTS = {"country": 3.0, "category": 2.5, "history": 1.5, "reading": 1.0, "publisher": 1.2, "recency": 2.0}


def profile(user_id):
    p = {"countries": {r["country_id"] for r in db.q("SELECT country_id FROM user_countries WHERE user_id=%s", (user_id,))},
         "categories": {r["category_id"] for r in db.q("SELECT category_id FROM user_categories WHERE user_id=%s", (user_id,))},
         "publishers": {r["publisher"] for r in db.q("SELECT publisher FROM user_publishers WHERE user_id=%s", (user_id,))},
         "intl": db.val("SELECT intl_discovery FROM users WHERE id=%s", (user_id,)) or False,
         "languages": db.val("SELECT languages FROM users WHERE id=%s", (user_id,)) or []}
    clicks, time_, pub = defaultdict(float), defaultdict(float), defaultdict(float)
    # Recent activity counts more: weight halves every 7 days.
    for r in db.q("""SELECT a.category_id, a.publisher_name, e.event, e.duration_seconds,
                       extract(epoch FROM now()-e.created_at)/86400 AS age
                     FROM article_events e JOIN articles a ON a.id=e.article_id
                     WHERE e.user_id=%s AND e.created_at > now()-interval '60 days'""", (user_id,)):
        decay = 0.5 ** (float(r["age"]) / 7)
        if r["event"] == "read":
            time_[r["category_id"]] += min(r["duration_seconds"], 600) * decay
        else:
            clicks[r["category_id"]] += decay
            pub[r["publisher_name"]] += decay
    norm = lambda d: {k: v / max(d.values()) for k, v in d.items() if max(d.values()) > 0}
    p.update(click_cat=norm(clicks), time_cat=norm(time_), click_pub=norm(pub))
    return p


def score(a, countries, p, age_hours):
    in_selection = bool(p["countries"] & set(countries))
    s = {"country": 1.0 if in_selection else 0.0,
         "category": 1.0 if a["category_id"] in p["categories"] else 0.0,
         "history": p["click_cat"].get(a["category_id"], 0),
         "reading": p["time_cat"].get(a["category_id"], 0),
         "publisher": 1.0 if a["publisher_name"] in p["publishers"] else 0.6 * p["click_pub"].get(a["publisher_name"], 0),
         "recency": math.exp(-age_hours / 36)}
    return sum(WEIGHTS[k] * v for k, v in s.items()), s


def diversify(ranked, penalty=0.8):
    """Greedy re-rank: each repeat of a country costs `penalty`, so one country cannot fill the list."""
    queues = defaultdict(list)
    for item in ranked:
        queues[item["bucket"]].append(item)
    used, out = defaultdict(int), []
    while queues:
        best = max(queues, key=lambda b: queues[b][0]["score"] - penalty * used[b])
        out.append(queues[best].pop(0))
        used[best] += 1
        if not queues[best]:
            del queues[best]
    return out


@rpc.method
def recommend(user_id, limit=120, category_id=None):
    p = profile(user_id)
    if not p["countries"] and not p["intl"]:
        return []
    rows = db.q(f"""SELECT a.id, a.category_id, a.publisher_name, a.source_country_id,
          extract(epoch FROM now()-a.published_at)/3600 AS age,
          ARRAY(SELECT country_id FROM article_countries x WHERE x.article_id=a.id ORDER BY score DESC) AS countries
        FROM articles a
        WHERE {VISIBLE} AND a.published_at > now()-interval '7 days'
          AND (%(cat)s::int IS NULL OR a.category_id=%(cat)s)
          AND (cardinality(%(langs)s::text[])=0 OR a.language=ANY(%(langs)s::text[]))
          AND (%(intl)s OR EXISTS (SELECT 1 FROM article_countries x WHERE x.article_id=a.id AND x.country_id=ANY(%(c)s)))
          AND NOT EXISTS (SELECT 1 FROM article_events e WHERE e.article_id=a.id AND e.user_id=%(u)s)
        ORDER BY a.published_at DESC LIMIT 1000""",
                {"cat": category_id, "intl": p["intl"], "c": list(p["countries"]), "u": user_id, "langs": p["languages"]})
    ranked = []
    for a in rows:
        total, parts = score(a, a["countries"], p, float(a["age"]))
        selected = [c for c in a["countries"] if c in p["countries"]]
        reasons = [name for name in ("category", "history", "publisher") if parts[name] > 0]
        ranked.append({"id": a["id"], "score": round(total, 4), "reasons": reasons,
                       "bucket": selected[0] if selected else 0})
    ranked.sort(key=lambda x: -x["score"])
    return diversify(ranked)[:limit]


@rpc.method
def trending(country_ids, limit=6):
    """Stories carried by many publishers and opened by many readers in the last 48 hours."""
    if not country_ids:
        return []
    return db.q(f"""SELECT a.id,
          (SELECT count(*) FROM articles d WHERE d.duplicate_of=a.id AND d.deleted_at IS NULL) AS extra_publishers,
          (SELECT count(*) FROM article_events e WHERE e.article_id=a.id AND e.event='click'
             AND e.created_at > now()-interval '48 hours') AS clicks
        FROM articles a WHERE {VISIBLE} AND a.published_at > now()-interval '48 hours'
          AND EXISTS (SELECT 1 FROM article_countries x WHERE x.article_id=a.id AND x.country_id=ANY(%s))
        ORDER BY 2*(SELECT count(*) FROM articles d WHERE d.duplicate_of=a.id) +
                 (SELECT count(*) FROM article_events e WHERE e.article_id=a.id AND e.event='click'
                    AND e.created_at > now()-interval '48 hours') DESC, a.published_at DESC LIMIT %s""",
                (country_ids, limit))


app = rpc.app()
