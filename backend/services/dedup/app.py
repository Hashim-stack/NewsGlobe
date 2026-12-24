"""TF-IDF + cosine similarity duplicate detection against recent original articles."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from common import db
from common.rpc import Dispatcher, RPCError

rpc = Dispatcher("dedup")


# The default tokenizer splits Hindi words at vowel signs, so Devanagari is listed explicitly.
TOKENS = r"(?u)[\w\u0900-\u0963\u0971-\u097F]{2,}"


def similarities(text, corpus):
    if not corpus:
        return []
    try:
        vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True, token_pattern=TOKENS)
        matrix = vectorizer.fit_transform(corpus + [text])
    except ValueError:  # only stop words
        return []
    return [float(min(s, 1.0)) for s in linear_kernel(matrix[-1], matrix[:-1])[0]]


def most_similar(text, corpus):
    scores = similarities(text, corpus)
    if not scores:
        return None, 0.0
    i = max(range(len(scores)), key=scores.__getitem__)
    return i, scores[i]


def candidates(a):
    window = int(db.setting("duplicate_window_hours", 72))
    return db.q("""SELECT id,title,summary FROM articles
        WHERE id<>%s AND duplicate_of IS NULL AND deleted_at IS NULL AND moderation_status<>'invalid'
          AND processing_status<>'pending' AND language=%s
          AND published_at BETWEEN %s - make_interval(hours=>%s) AND %s + make_interval(hours=>%s)
        ORDER BY published_at DESC LIMIT 3000""",
                (a["id"], a["language"], a["published_at"], window, a["published_at"], window))


def as_text(r):
    # Titles are repeated so headline overlap weighs more than boilerplate in summaries.
    return f"{r['title']} {r['title']} {r['summary']}"


@rpc.method
def check(article_id):
    a = db.one("SELECT * FROM articles WHERE id=%s", (article_id,))
    if not a:
        raise RPCError("Article not found")
    threshold = float(db.setting("duplicate_threshold", 0.55))
    rows = candidates(a)
    i, score = most_similar(as_text(a), [as_text(r) for r in rows])
    return {"score": round(score, 4), "duplicate_of": rows[i]["id"] if i is not None and score >= threshold else None}


@rpc.method
def related(article_id, minimum=0.2, limit=8):
    """Stories close to this one without being duplicates: other angles on the same event."""
    a = db.one("SELECT * FROM articles WHERE id=%s", (article_id,))
    if not a:
        raise RPCError("Article not found")
    rows = candidates(a)
    scored = sorted(zip(similarities(as_text(a), [as_text(r) for r in rows]), [r["id"] for r in rows]), reverse=True)
    return [{"id": i, "score": round(s, 4)} for s, i in scored if s >= minimum][:limit]


app = rpc.app()
