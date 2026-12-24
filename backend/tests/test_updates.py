import re

from conftest import FEEDS, PASSWORD, rss

from common import db, mailer
from services.collector import digest, geo, jobs


def test_removed_country(client, make_user):
    u = make_user("il@example.com")
    assert client().get("/api/news/country/israel").status_code == 404
    assert u.put("/api/users/me/countries", json={"countries": ["IL"]}).status_code == 422
    assert not db.q("SELECT 1 FROM news_sources WHERE rss_url ILIKE '%%timesofisrael%%'")
    assert client().get("/api/news/country/palestine").status_code == 200


def capture(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


def token(sent):
    return re.search(r"token=([\w.\-]+)", sent[-1][2]).group(1)


def test_verify_and_reset(client, monkeypatch):
    sent, c = capture(monkeypatch), client()
    c.post("/api/auth/register", json={"name": "V", "email": "v@example.com", "password": PASSWORD})
    assert c.get("/api/auth/me").json()["email_verified"] is False
    t = token(sent)
    assert c.post("/api/auth/verify", json={"token": t}).status_code == 200
    assert c.post("/api/auth/verify", json={"token": t}).status_code == 422  # single use
    assert c.get("/api/auth/me").json()["email_verified"] is True

    before = len(sent)
    a = c.post("/api/auth/forgot", json={"email": "nobody@example.com"})
    b = c.post("/api/auth/forgot", json={"email": "v@example.com"})
    assert a.json() == b.json() and len(sent) == before + 1  # does not reveal which accounts exist
    t = token(sent)
    assert c.post("/api/auth/reset", json={"token": t, "password": "short"}).status_code == 422
    assert c.post("/api/auth/reset", json={"token": t, "password": "brand-new-pass-2"}).status_code == 200
    assert c.get("/api/auth/me").status_code == 401  # old session ended
    assert c.post("/api/auth/reset", json={"token": t, "password": "brand-new-pass-3"}).status_code == 422
    assert c.post("/api/auth/login", json={"email": "v@example.com", "password": "brand-new-pass-2"}).status_code == 200


def test_hindi_detection():
    found = [iso for iso, _ in geo.detect("भारत और अमेरिका के बीच समझौता", "दिल्ली में बैठक")]
    assert found == ["IN", "US"]
    assert [iso for iso, _ in geo.detect("भारतीय टीम की जीत")] == ["IN"]


def test_hindi_compare_bookmarks_digest(feed_server, make_user, monkeypatch):
    sent = capture(monkeypatch)
    admin = make_user("boss2@example.com", "admin")
    story = ("भारत ने नई रेल लाइन का उद्घाटन किया", "दिल्ली में अधिकारियों ने नई रेल परियोजना शुरू की।")
    FEEDS["/h1.xml"] = rss([(story[0], "https://a.example/h", story[1]),
                            ("Nepal hydropower dam opens in Kathmandu valley", "https://a.example/n", "Engineers in Kathmandu opened the hydropower dam.")])
    FEEDS["/h2.xml"] = rss([(story[0], "https://b.example/h", story[1]),
                            ("Nepal hydropower dam opens in Kathmandu valley today", "https://b.example/n", "Engineers in Kathmandu opened the hydropower dam.")])
    for name, path, cc in [("One", "/h1.xml", "IN"), ("Two", "/h2.xml", "GB")]:
        sid = admin.post("/api/admin/sources", json={"name": name, "rss_url": feed_server + path, "website_url": "https://a.example",
                         "country": cc, "is_active": True}).json()["id"]
        admin.post(f"/api/admin/sources/{sid}/collect")
    while jobs.run_next():
        pass
    listing = admin.get("/api/compare").json()
    assert listing["total"] >= 2  # includes the Hindi headline: its words are not split apart
    aid = next(a["id"] for a in listing["items"] if "Nepal" in a["title"])
    cov = admin.get(f"/api/news/{aid}/coverage").json()
    assert {a["source_country"]["code"] for a in cov["same_story"]} == {"IN", "GB"}

    u = make_user("saver@example.com")
    assert u.put(f"/api/users/me/bookmarks/{aid}").status_code == 200
    assert u.get("/api/users/me/bookmarks").json()["total"] == 1
    assert u.get("/api/users/me/bookmarks/ids").json() == [aid]
    u.delete(f"/api/users/me/bookmarks/{aid}")
    assert u.get("/api/users/me/bookmarks").json()["total"] == 0

    u.put("/api/users/me/countries", json={"countries": ["NP", "IN"]})
    u.put("/api/users/me/preferences", json={"digest": True, "languages": ["en"]})
    assert u.get("/api/news").json()["items"] and all(a["language"] == "en" for a in u.get("/api/news").json()["items"])
    db.q("UPDATE users SET email_verified=true WHERE id=%s", (u.uid,))
    db.q("UPDATE settings SET value='0' WHERE key='digest_hour_utc'")
    assert digest.due()
    assert digest.send_all()["sent"] == 1 and not digest.due()  # once a day
    assert sent[-1][0] == "saver@example.com"
    t = token(sent)
    assert u.post("/api/auth/unsubscribe", json={"token": t + "x"}).status_code == 422
    assert u.post("/api/auth/unsubscribe", json={"token": t}).status_code == 200
    assert db.val("SELECT digest FROM users WHERE id=%s", (u.uid,)) is False


def test_review_window(client, make_user):
    admin = make_user("boss3@example.com", "admin")
    aid = db.val("""INSERT INTO articles(publisher_name,source_country_id,title,url,canonical_url,published_at,processing_status)
        VALUES ('W',(SELECT id FROM countries WHERE iso2_code='IN'),'Waiting story','https://w.example/1','https://w.example/1',
                now(),'processed') RETURNING id""")
    assert admin.put("/api/admin/settings", json={"review_window_minutes": 10}).status_code == 200
    try:
        read = lambda: client().get(f"/api/news/{aid}").status_code
        assert read() == 404  # held for review
        waiting = admin.get("/api/admin/articles?moderation_status=waiting").json()["items"]
        assert aid in [a["id"] for a in waiting] and waiting[0]["publishes_at"]
        admin.patch(f"/api/admin/articles/{aid}", json={"moderation_status": "reviewed"})
        assert read() == 200  # approving publishes at once
        admin.patch(f"/api/admin/articles/{aid}", json={"moderation_status": "published"})
        db.q("UPDATE articles SET collected_at=now()-interval '11 minutes' WHERE id=%s", (aid,))
        assert read() == 200  # released on its own
        admin.patch(f"/api/admin/articles/{aid}", json={"moderation_status": "hidden"})
        assert read() == 404  # admin can still remove it
    finally:
        db.q("UPDATE settings SET value='0' WHERE key='review_window_minutes'")


def test_qa_regressions(client, make_user):
    admin, anon = make_user("boss4@example.com", "admin"), client()
    for path in ["/api/news?q=%00", "/api/news?page=99999999999999999999", "/api/countries?q=%00", "/api/news/country/%00"]:
        assert anon.get(path).status_code < 500, path
    assert anon.get("/api/news/abc").status_code == 404
    assert anon.get("/api/news?date_to=9999-12-31").status_code == 200
    assert admin.get("/api/admin/articles?date_to=9999-12-31").status_code == 200
    assert admin.get("/api/admin/sources?active=abc").status_code == 422
    assert anon.post("/api/auth/register", json={"name": "   ", "email": "b@example.com", "password": PASSWORD}).status_code == 422
    assert admin.put("/api/users/me/preferences", json={"categories": ["nope"]}).status_code == 422
    assert "default-src 'self'" in anon.get("/health").headers["content-security-policy"]
    ids = [db.val("""INSERT INTO articles(publisher_name,source_country_id,title,url,canonical_url,published_at,processing_status)
        VALUES ('R',(SELECT id FROM countries WHERE iso2_code='IN'),'Takedown','https://r.example/%s','https://r.example/%s',
                now(),'processed') RETURNING id""" % (n, n)) for n in (1, 2)]
    db.q("UPDATE articles SET duplicate_of=%s, processing_status='duplicate' WHERE id=%s", (ids[0], ids[1]))
    assert admin.patch(f"/api/admin/articles/{ids[0]}", json={"title": "   "}).status_code == 422
    admin.patch(f"/api/admin/articles/{ids[0]}", json={"moderation_status": "hidden"})
    assert admin.delete(f"/api/admin/articles/{ids[0]}").status_code == 204
    assert anon.get(f"/api/news/{ids[1]}").status_code == 404  # the other report does not resurface
    assert admin.delete(f"/api/admin/articles/{ids[0]}").status_code == 404
    assert admin.get(f"/api/admin/articles/{ids[0]}").status_code == 404


def test_malformed_feed_values():
    from services.collector.collect import normalize
    item = normalize(rss([("A&#0;B&#8;", "https://e.example/1", "d&#1;")]))[0]
    assert item["title"] == "AB" and item["summary"] == "d"
    old = b'<rss version="2.0"><channel><item><title>t</title><link>https://e.example/2</link><pubDate>Mon, 01 Jan 0001 00:00:00 GMT</pubDate></item></channel></rss>'
    assert normalize(old)[0]["published_at"].year >= 2000


def test_old_news_is_removed_but_saved_articles_stay(make_user):
    from services.collector import cleanup

    reader = make_user("keeper@example.com")

    def add(name, age, dup=None):
        url = f"https://example.com/ret/{name}"
        return db.val("""INSERT INTO articles(title,publisher_name,source_country_id,url,canonical_url,
                                              published_at,collected_at,duplicate_of)
                         VALUES (%s,'P',(SELECT id FROM countries WHERE iso2_code='IN'),%s,%s,
                                 now()-make_interval(days=>%s),now()-make_interval(days=>%s),%s) RETURNING id""",
                      (name, url, url, age, age, dup))

    old, saved, new = add("old", 40), add("saved", 40), add("new", 1)
    copy = add("copy-of-old", 29, old)
    db.q("INSERT INTO bookmarks(user_id,article_id) VALUES (%s,%s)", (reader.uid, saved))
    cleanup.run()
    left = {r["id"] for r in db.q("SELECT id FROM articles WHERE id=ANY(%s)", ([old, saved, new, copy],))}
    assert left == {saved, new}
    db.q("UPDATE settings SET value='0' WHERE key='retention_days'")
    kept = add("forever", 400)
    cleanup.run()
    assert db.val("SELECT 1 FROM articles WHERE id=%s", (kept,))
    db.q("UPDATE settings SET value='30' WHERE key='retention_days'")
