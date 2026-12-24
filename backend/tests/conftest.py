"""Tests run against a real PostgreSQL database (TEST_DATABASE_URL), which is wiped first."""
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TEST_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_URL or "test" not in TEST_URL:
    raise RuntimeError("Set TEST_DATABASE_URL to a disposable database whose URL contains 'test' (it is wiped).")
os.environ.update(DATABASE_URL=TEST_URL, JWT_SECRET="t" * 40, RPC_TOKEN="r" * 40, ALLOW_PRIVATE_FEEDS="1",
                  COOKIE_SECURE="false")

import pytest
from fastapi.testclient import TestClient

from common import db, rpc

FEEDS = {}


class Feed(BaseHTTPRequestHandler):
    def do_GET(self):
        body = FEEDS.get(self.path)
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write(body or b"missing")

    def log_message(self, *a):
        pass


def rss(items):
    xml = "".join(f"<item><title>{t}</title><link>{u}</link><description>{d}</description></item>" for t, u, d in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>Fixture</title>{xml}</channel></rss>'.encode()


@pytest.fixture(scope="session")
def feed_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Feed)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture(scope="session", autouse=True)
def database():
    import cli
    db.q("DROP SCHEMA public CASCADE")
    db.q("CREATE SCHEMA public")
    cli.migrate()
    cli.seed()
    db.q("UPDATE settings SET value='0' WHERE key='review_window_minutes'")
    from services.classifier.app import rpc as classifier, register_models
    from services.collector.app import rpc as collector
    from services.dedup.app import rpc as dedup
    from services.recommender.app import rpc as recommender
    rpc.LOCAL.update(classifier=classifier, collector=collector, dedup=dedup, recommender=recommender)
    register_models()
    yield
    db.close()


@pytest.fixture
def client():
    from services.gateway.app import app
    return lambda: TestClient(app, headers={"X-Requested-With": "newsglobe"})


PASSWORD = "correct-horse-9"


@pytest.fixture
def make_user(client):
    from common.security import hash_password

    def make(email, role="user"):
        db.q("""INSERT INTO users(name,email,password_hash,role) VALUES ('T',%s,%s,%s)
                ON CONFLICT ((lower(email))) DO NOTHING""", (email, hash_password(PASSWORD), role))
        c = client()
        assert c.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
        c.uid = db.val("SELECT id FROM users WHERE email=%s", (email,))
        return c

    return make
