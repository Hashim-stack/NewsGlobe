"""Admin command line: migrate, seed, create-admin, verify-sources, collect.  Run: python cli.py <command>"""
import argparse
import getpass
import json
import sys

from common import db
from common.config import BACKEND
from common.countries import iso_countries
from common.security import hash_password, validate_password


def migrate():
    db.q("CREATE TABLE IF NOT EXISTS schema_migrations(name text PRIMARY KEY, applied_at timestamptz DEFAULT now())")
    done = {r["name"] for r in db.q("SELECT name FROM schema_migrations")}
    for f in sorted((BACKEND / "db" / "migrations").glob("*.sql")):
        if f.name not in done:
            with db.tx() as c:
                c.execute(f.read_text())
                c.execute("INSERT INTO schema_migrations(name) VALUES (%s)", (f.name,))
            print("applied", f.name)


def seed():
    with db.tx() as c:
        for row in iso_countries():
            c.execute("""INSERT INTO countries(name,iso2_code,iso3_code,slug,flag_emoji) VALUES (%s,%s,%s,%s,%s)
                         ON CONFLICT (iso2_code) DO NOTHING""", row)
        c.execute("UPDATE countries SET is_active=false WHERE iso2_code='IL' AND NOT EXISTS (SELECT 1 FROM news_sources)")
        # Sources are inserted INACTIVE. verify-sources (or the admin panel) activates the ones that work.
        for s in json.loads((BACKEND / "data" / "sources.json").read_text()):
            c.execute("""INSERT INTO news_sources(name,rss_url,website_url,source_country_id,language,category_id,is_domestic)
                         SELECT %s,%s,%s,(SELECT id FROM countries WHERE iso2_code=%s),%s,
                                (SELECT id FROM categories WHERE slug=%s),%s
                         ON CONFLICT DO NOTHING""",
                      (s["name"], s["rss_url"], s["website_url"], s["country"], s["language"], s["category"], s["domestic"]))
    print("countries:", db.val("SELECT count(*) FROM countries"), "sources:", db.val("SELECT count(*) FROM news_sources"))


def create_admin(email, name):
    pw = sys.stdin.readline().rstrip("\n") if not sys.stdin.isatty() else getpass.getpass("Admin password: ")
    if sys.stdin.isatty() and pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match")
    problem = validate_password(pw)
    if problem:
        sys.exit(problem)
    existing = db.one("SELECT id FROM users WHERE lower(email)=lower(%s)", (email,))
    if existing:
        db.q("UPDATE users SET role='admin', status='active', password_hash=%s, token_version=token_version+1 WHERE id=%s",
             (hash_password(pw), existing["id"]))
        uid = existing["id"]
        print("Existing user promoted to admin and password reset.")
    else:
        uid = db.val("""INSERT INTO users(name,email,password_hash,role,onboarded,email_verified) VALUES (%s,%s,%s,'admin',true,true)
                        RETURNING id""", (name, email.lower(), hash_password(pw)))
        print("Admin created.")
    db.q("INSERT INTO audit_logs(admin_id,action,entity_type,entity_id) VALUES (%s,'admin.cli_create','user',%s)", (uid, str(uid)))


def reset_password(email):
    """For a reader or admin who forgot their password. The role stays as it is."""
    user = db.one("SELECT id FROM users WHERE lower(email)=lower(%s)", (email,))
    if not user:
        sys.exit("No account with that email")
    pw = sys.stdin.readline().rstrip("\n") if not sys.stdin.isatty() else getpass.getpass("New password: ")
    if sys.stdin.isatty() and pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match")
    problem = validate_password(pw)
    if problem:
        sys.exit(problem)
    db.q("UPDATE users SET password_hash=%s, token_version=token_version+1 WHERE id=%s", (hash_password(pw), user["id"]))
    print("Password changed. Earlier sessions are signed out.")


def verify_sources():
    from services.collector.collect import test_feed
    ok = 0
    rows = db.q("SELECT id,name,rss_url FROM news_sources ORDER BY id")
    for s in rows:
        r = test_feed(s["rss_url"])
        db.q("UPDATE news_sources SET is_active=%s, last_error=%s WHERE id=%s", (r["ok"], r.get("error"), s["id"]))
        ok += r["ok"]
        print(("OK    " if r["ok"] else "FAIL  ") + s["name"] + ("" if r["ok"] else f"  ({r['error']})"))
    print(f"{ok}/{len(rows)} sources verified and activated")


def collect():
    db.q("INSERT INTO jobs(type) VALUES ('collect_all')")
    print("Collection job queued; the collector service will pick it up.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("migrate", "seed", "verify-sources", "collect"):
        sub.add_parser(n)
    a = sub.add_parser("create-admin")
    a.add_argument("--email", required=True)
    a.add_argument("--name", default="Administrator")
    sub.add_parser("reset-password").add_argument("--email", required=True)
    args = ap.parse_args()
    {"migrate": migrate, "seed": seed, "verify-sources": verify_sources, "collect": collect,
     "create-admin": lambda: create_admin(args.email, args.name),
     "reset-password": lambda: reset_password(args.email)}[args.cmd]()
