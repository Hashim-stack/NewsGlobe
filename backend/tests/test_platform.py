import pytest
from conftest import FEEDS, rss

from common import db, net
from services.collector import geo, jobs


def drain():
    while jobs.run_next():
        pass


# ---- countries and news_country detection
def test_iso_countries_and_slugs(client):
    c = client().get("/api/countries").json()
    assert len(c) == 248 and "israel" not in {x["slug"] for x in c}  # removed by the site owner
    slugs = {x["slug"] for x in c}
    assert {"india", "united-states", "united-kingdom", "uae"} <= slugs
    assert client().get("/api/countries?q=ind").json()


@pytest.mark.parametrize("title,expected", [
    ("Sensex closes higher in Mumbai", ["IN"]),
    ("US and China resume trade talks", ["CN", "US"]),
    ("Let us talk about the Indian Ocean", []),
    ("South Sudan peace deal signed", ["SS"]),
    ("Michael Jordan opens a restaurant", []),
])
def test_story_country_detection(title, expected):
    assert sorted(iso for iso, _ in geo.detect(title)) == sorted(expected)


@pytest.mark.parametrize("url", ["http://127.0.0.1/x", "http://169.254.169.254/", "file:///etc/passwd", "http://10.0.0.1/"])
def test_ssrf_blocked(url, monkeypatch):
    monkeypatch.delenv("ALLOW_PRIVATE_FEEDS")
    with pytest.raises(ValueError):
        net.check_url(url)


# ---- auth and RBAC
ADMIN_GETS = ["dashboard", "users", "users/1", "articles", "sources", "countries", "ml/statistics", "analytics",
              "services/health", "jobs", "audit-logs", "settings"]


def test_admin_routes_require_admin(client, make_user):
    anon, user = client(), make_user("plain@example.com")
    for path in ADMIN_GETS:
        assert anon.get(f"/api/admin/{path}").status_code == 401, path
        assert user.get(f"/api/admin/{path}").status_code == 403, path
    for method, path in [("patch", "users/1/role"), ("post", "sources"), ("delete", "articles/1"),
                         ("post", "jobs/1/retry"), ("put", "settings")]:
        assert user.request(method, f"/api/admin/{path}", json={}).status_code == 403, path


def test_every_admin_get_works(make_user):
    admin = make_user("boss@example.com", "admin")
    for path in ADMIN_GETS:
        if path != "users/1":
            assert admin.get(f"/api/admin/{path}").status_code == 200, path
    assert admin.get(f"/api/admin/users/{admin.uid}").status_code == 200


def test_csrf_header_required(client):
    c = client()
    del c.headers["X-Requested-With"]
    assert c.post("/api/auth/login", json={"email": "a@b.co", "password": "x"}).status_code == 403


def test_registration_cannot_choose_role(client):
    r = client().post("/api/auth/register", json={"name": "N", "email": "new@example.com",
                                                  "password": "long-enough-1", "role": "admin"})
    assert r.status_code == 201 and r.json()["role"] == "user"


def test_suspension_and_safeguards(make_user):
    admin, victim = make_user("boss@example.com", "admin"), make_user("victim@example.com")
    assert admin.patch(f"/api/admin/users/{admin.uid}/role", json={"role": "user"}).status_code == 409
    assert admin.patch(f"/api/admin/users/{admin.uid}/status", json={"status": "suspended"}).status_code == 409
    assert victim.get("/api/auth/me").status_code == 200
    assert admin.patch(f"/api/admin/users/{victim.uid}/status", json={"status": "suspended"}).status_code == 200
    assert victim.get("/api/auth/me").status_code == 401  # existing session is revoked at once
    assert any(x["action"] == "user.status" for x in admin.get("/api/admin/audit-logs").json()["items"])


# ---- preferences
def test_country_preferences(make_user):
    u = make_user("prefs@example.com")
    r = u.put("/api/users/me/countries", json={"countries": ["IN", "us", "GB"]})
    assert [c["code"] for c in r.json()] == ["IN", "US", "GB"]
    assert len(u.post("/api/users/me/countries", json={"country": "AE"}).json()) == 4
    assert len(u.delete("/api/users/me/countries/AE").json()) == 3
    assert u.put("/api/users/me/countries", json={"countries": ["ZZ"]}).status_code == 422
    assert u.get("/api/news?countries=IN,QQ").status_code == 422


# ---- full pipeline: feed -> countries -> dedup -> CNN -> API -> recommendations
def test_pipeline_end_to_end(feed_server, make_user):
    admin = make_user("boss@example.com", "admin")
    base = "https://publisher.example/"
    FEEDS["/uk.xml"] = rss([
        ("Indian central bank holds interest rates as inflation cools", base + "rbi",
         "The Reserve Bank in Mumbai kept borrowing costs unchanged, citing slower price growth and steady markets."),
        ("British software firm unveils new microchip for smartphones", base + "chip?utm_source=rss",
         "The London technology company says its processor will run artificial intelligence on mobile devices."),
    ])
    FEEDS["/us.xml"] = rss([
        ("Indian central bank holds interest rates as inflation cools down", "https://other.example/rbi",
         "Reserve Bank in Mumbai kept borrowing costs unchanged, citing slower price growth and steady markets."),
        ("American striker scores twice to win championship final", "https://other.example/goal",
         "The United States team won the cup after a dramatic match in Texas."),
    ])
    ids = []
    for name, path, country in [("Fixture UK", "/uk.xml", "GB"), ("Fixture US", "/us.xml", "US")]:
        r = admin.post("/api/admin/sources", json={"name": name, "rss_url": feed_server + path,
                       "website_url": "https://publisher.example", "country": country, "is_active": True})
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    for sid in ids:
        assert admin.post(f"/api/admin/sources/{sid}/collect").status_code == 202
    drain()
    jobs_ = admin.get("/api/admin/jobs").json()["items"]
    assert all(j["status"] == "succeeded" for j in jobs_), [j["error"] for j in jobs_]

    rows = db.q("SELECT * FROM articles ORDER BY id")
    assert len(rows) == 4
    dup = [r for r in rows if r["duplicate_of"]]
    assert len(dup) == 1 and dup[0]["publisher_name"] == "Fixture US" and dup[0]["url"] == "https://other.example/rbi"
    assert rows[1]["canonical_url"] == base + "chip"

    india = admin.get("/api/news/country/india").json()
    assert india["total"] == 1
    story = india["items"][0]
    assert story["source_country"]["code"] == "GB" and story["news_countries"][0]["code"] == "IN"
    assert story["duplicate_count"] == 1
    assert admin.get(f"/api/news/{dup[0]['id']}").json()["id"] == story["id"]
    cats = {r["title"][:6]: r["category_method"] for r in rows if not r["duplicate_of"]}
    assert set(cats.values()) <= {"cnn", "none"} and "cnn" in cats.values()

    # collecting again adds nothing
    admin.post(f"/api/admin/sources/{ids[0]}/collect")
    drain()
    assert db.val("SELECT count(*) FROM articles") == 4

    u = make_user("reader@example.com")
    u.put("/api/users/me/countries", json={"countries": ["IN", "US", "CA"]})
    u.put("/api/users/me/preferences", json={"categories": ["business"]})
    home = u.get("/api/news/home").json()
    assert [s["key"] for s in home["sections"]] == ["top", "IN", "US", "CA", "international", "trending"]
    canada = home["sections"][3]
    assert canada["articles"] == [] and "No articles" in canada["message"]
    recs = u.get("/api/recommendations").json()
    titles = [a["title"] for a in recs["items"]]
    assert titles and not any("British software" in t for t in titles)  # outside selected countries
    assert u.post(f"/api/news/{recs['items'][0]['id']}/events",
                  json={"event": "click", "from_recommendation": True}).status_code == 201
    assert admin.get("/api/admin/analytics").json()["recommendations"]["clicks"] == 1
    u.put("/api/users/me/preferences", json={"intl_discovery": True})
    assert any("British software" in a["title"] for a in u.get("/api/recommendations").json()["items"])

    # publisher-country fallback is labelled
    fb = u.get("/api/news/country/united-kingdom").json()
    assert fb["total"] >= 1

    # article admin: correct metadata, hide, delete promotes the duplicate
    aid = story["id"]
    r = admin.patch(f"/api/admin/articles/{aid}", json={"category_id": 2, "news_countries": ["IN", "GB"]})
    assert r.status_code == 200 and r.json()["category_method"] == "manual" and len(r.json()["news_countries"]) == 2
    assert r.json()["url"] == base + "rbi"
    admin.patch(f"/api/admin/articles/{aid}", json={"moderation_status": "hidden"})
    assert u.get(f"/api/news/{aid}").status_code == 404
    assert admin.delete(f"/api/admin/articles/{aid}").status_code == 204
    assert db.one("SELECT duplicate_of FROM articles WHERE id=%s", (dup[0]["id"],))["duplicate_of"] is None


def test_source_validation_retry_and_settings(feed_server, make_user):
    admin = make_user("boss@example.com", "admin")
    body = {"name": "Broken", "rss_url": feed_server + "/nope.xml", "website_url": "https://x.example", "country": "IN"}
    assert admin.post("/api/admin/sources", json={**body, "is_active": True}).status_code == 422
    sid = admin.post("/api/admin/sources", json=body).json()["id"]
    assert admin.post("/api/admin/sources", json=body).status_code == 409
    assert admin.patch(f"/api/admin/sources/{sid}", json={"is_active": True}).status_code == 422
    assert admin.post(f"/api/admin/sources/{sid}/test").json()["ok"] is False
    assert admin.post(f"/api/admin/sources/{sid}/collect").status_code == 409
    FEEDS["/flaky.xml"] = rss([("Kenya opens new railway", "https://x.example/k", "Nairobi officials attended.")])
    assert admin.patch(f"/api/admin/sources/{sid}", json={"rss_url": feed_server + "/flaky.xml", "is_active": True}).status_code == 200
    saved = FEEDS.pop("/flaky.xml")
    job = admin.post(f"/api/admin/sources/{sid}/collect").json()["job_id"]
    drain()
    assert db.val("SELECT status FROM jobs WHERE id=%s", (job,)) == "failed"
    assert db.val("SELECT consecutive_failures FROM news_sources WHERE id=%s", (sid,)) == 1
    FEEDS["/flaky.xml"] = saved
    new = admin.post(f"/api/admin/jobs/{job}/retry").json()["job_id"]
    drain()
    assert db.val("SELECT status FROM jobs WHERE id=%s", (new,)) == "succeeded"
    assert admin.post(f"/api/admin/jobs/{new}/retry").status_code == 409
    assert admin.delete(f"/api/admin/sources/{sid}").status_code == 204
    assert db.val("SELECT count(*) FROM articles WHERE publisher_name='Broken'") == 1
    assert admin.put("/api/admin/settings", json={"duplicate_threshold": 2}).status_code == 422
    assert admin.put("/api/admin/settings", json={"duplicate_threshold": 0.6}).json()["duplicate_threshold"] == 0.6
    kenya = db.val("SELECT id FROM countries WHERE iso2_code='KE'")
    assert admin.patch(f"/api/admin/countries/{kenya}", json={"is_active": False}).status_code == 200
    assert admin.get("/api/news?countries=KE").status_code == 422


def test_recommendation_diversity():
    from services.recommender.app import diversify
    ranked = [{"score": 10 - i * 0.1, "bucket": "IN", "id": i} for i in range(5)] + [{"score": 9, "bucket": "US", "id": 9}]
    assert 9 in [x["id"] for x in diversify(ranked)[:3]]


def test_rpc_rejects_bad_token():
    from fastapi.testclient import TestClient
    from services.dedup.app import app
    assert TestClient(app).post("/rpc", json={"jsonrpc": "2.0", "id": 1, "method": "health"}).status_code == 401
