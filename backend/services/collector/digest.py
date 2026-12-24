"""Daily email of each subscriber's top recommended stories."""
import datetime as dt

from common import db, mailer
from common.rpc import call
from common.visibility import VISIBLE

DUE = """status='active' AND digest AND email_verified
         AND (last_digest_on IS NULL OR last_digest_on < (now() AT TIME ZONE 'utc')::date)"""


def due():
    hour = int(db.setting("digest_hour_utc", 2))
    return dt.datetime.now(dt.timezone.utc).hour >= hour and bool(db.one(f"SELECT 1 FROM users WHERE {DUE} LIMIT 1"))


def send_all():
    sent = failed = skipped = 0
    for user in db.q(f"SELECT id,email,name FROM users WHERE {DUE} ORDER BY id"):
        ids = [r["id"] for r in call("recommender", "recommend", user_id=user["id"], limit=8)]
        rows = {r["id"]: r for r in db.q(
            f"SELECT a.id,a.title,a.publisher_name FROM articles a WHERE a.id=ANY(%s) AND {VISIBLE}", (ids,))}
        stories = [rows[i] for i in ids if i in rows]
        if stories:
            body = f"Hello {user['name']},\n\nToday's stories from your countries:\n\n"
            body += "".join(f"{s['title']} ({s['publisher_name']})\n{mailer.app_url()}/article/{s['id']}\n\n" for s in stories)
            body += f"Stop these emails: {mailer.app_url()}/unsubscribe?token={mailer.unsubscribe_token(user['id'])}\n"
            try:
                mailer.send(user["email"], "Your NewsGlobe daily digest", body)
                sent += 1
            except Exception as e:  # one bad mailbox must not stop the others; retried tomorrow
                db.log_error("collector", f"digest to user {user['id']}: {type(e).__name__}: {e}")
                failed += 1
        else:
            skipped += 1
        db.q("UPDATE users SET last_digest_on=(now() AT TIME ZONE 'utc')::date WHERE id=%s", (user["id"],))
    return {"sent": sent, "failed": failed, "no_stories": skipped}
