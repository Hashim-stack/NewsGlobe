"""Sends mail over SMTP. Without SMTP_HOST, messages are printed to the server console (local use only)."""
import hashlib
import hmac
import smtplib
import ssl
from email.message import EmailMessage

from .config import env, secret


def app_url():
    return env("APP_URL", "http://127.0.0.1:8000").rstrip("/")


def send(to, subject, body):
    host = env("SMTP_HOST")
    if not host:
        print(f"\n--- EMAIL (SMTP not configured) ---\nTo: {to}\nSubject: {subject}\n\n{body}\n---\n", flush=True)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = env("MAIL_FROM", env("SMTP_USER")), to, subject
    msg.set_content(body)
    port = int(env("SMTP_PORT", "587"))
    context = ssl.create_default_context()
    server = smtplib.SMTP_SSL(host, port, context=context, timeout=20) if port == 465 else smtplib.SMTP(host, port, timeout=20)
    with server:
        if port != 465:
            server.starttls(context=context)
        if env("SMTP_USER"):
            server.login(env("SMTP_USER"), env("SMTP_PASSWORD", required=True))
        server.send_message(msg)


def unsubscribe_token(user_id):
    mac = hmac.new(secret("JWT_SECRET").encode(), f"unsubscribe:{user_id}".encode(), hashlib.sha256).hexdigest()
    return f"{user_id}.{mac}"


def read_unsubscribe_token(token):
    uid = token.split(".")[0]
    if uid.isdigit() and hmac.compare_digest(unsubscribe_token(int(uid)).encode(), token.encode()):
        return int(uid)
