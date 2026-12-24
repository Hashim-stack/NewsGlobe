import hashlib
import secrets
import time
from collections import defaultdict, deque

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator

from common import db, mailer
from common.config import env
from common.security import SESSION_HOURS, check_password, hash_password, make_token, validate_password

from .deps import COOKIE, current_user

router = APIRouter(prefix="/api/auth")
_failures = defaultdict(deque)
_DUMMY = hash_password("constant-time-placeholder-1")


class Register(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v):
        if not v.strip():
            raise ValueError("Enter your name")
        return v.strip()


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


def public_user(u):
    return {k: u[k] for k in ("id", "name", "email", "role", "status", "onboarded", "intl_discovery",
                              "newspaper_view", "created_at",
                              "email_verified", "digest", "languages")}


def set_session(response, user):
    response.set_cookie(COOKIE, make_token(user), max_age=SESSION_HOURS * 3600, httponly=True, samesite="lax",
                        secure=env("COOKIE_SECURE") == "true", path="/")


def issue_token(user_id, purpose, hours):
    token = secrets.token_urlsafe(32)
    with db.tx() as c:  # only the newest link of each kind works
        c.execute("DELETE FROM auth_tokens WHERE user_id=%s AND purpose=%s", (user_id, purpose))
        c.execute("INSERT INTO auth_tokens(token_hash,user_id,purpose,expires_at) VALUES (%s,%s,%s,now()+make_interval(hours=>%s))",
                  (hashlib.sha256(token.encode()).hexdigest(), user_id, purpose, hours))
    return token


def use_token(conn, token, purpose):
    row = conn.execute("""UPDATE auth_tokens SET used_at=now() WHERE token_hash=%s AND purpose=%s
                          AND used_at IS NULL AND expires_at>now() RETURNING user_id""",
                       (hashlib.sha256(token.encode()).hexdigest(), purpose)).fetchone()
    if not row:
        raise HTTPException(422, "This link is invalid or has expired. Request a new one.")
    return row["user_id"]


def deliver(to, subject, body):
    try:
        mailer.send(to, subject, body)
    except Exception as e:
        db.log_error("gateway", f"email '{subject}' failed: {type(e).__name__}: {e}")


def send_verification(user, background):
    link = f"{mailer.app_url()}/verify?token={issue_token(user['id'], 'verify', 48)}"
    background.add_task(deliver, user["email"], "Confirm your NewsGlobe email",
                        f"Confirm your email address by opening this link (valid for 48 hours):\n{link}\n")


def throttle(key, limit=4):
    bucket, now = _failures[key], time.time()
    while bucket and now - bucket[0] > 900:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(429, "Too many requests. Try again in 15 minutes.")
    bucket.append(now)


class Email(BaseModel):
    email: str = Field(max_length=254)


class Token(BaseModel):
    token: str = Field(max_length=200)


class Reset(Token):
    password: str = Field(max_length=200)


@router.post("/forgot", status_code=202)
def forgot(body: Email, request: Request, background: BackgroundTasks):
    throttle(("forgot", request.client.host if request.client else "?"), 8)
    throttle(("forgot-email", body.email.lower()))
    user = db.one("SELECT * FROM users WHERE lower(email)=lower(%s) AND status='active'", (body.email,))
    if user:
        link = f"{mailer.app_url()}/reset-password?token={issue_token(user['id'], 'reset', 1)}"
        background.add_task(deliver, user["email"], "Reset your NewsGlobe password",
                            f"Choose a new password with this link (valid for 1 hour):\n{link}\n\nIf you did not ask for this, ignore it.\n")
    return {"message": "If an account exists for that email, a reset link has been sent."}  # same answer either way


@router.post("/reset")
def reset(body: Reset):
    problem = validate_password(body.password)
    if problem:
        raise HTTPException(422, problem)
    with db.tx() as c:
        uid = use_token(c, body.token, "reset")
        # Ends every existing session. Receiving the link also proves the address.
        c.execute("UPDATE users SET password_hash=%s, token_version=token_version+1, email_verified=true WHERE id=%s",
                  (hash_password(body.password), uid))
    return {"ok": True}


@router.post("/verify")
def verify(body: Token):
    with db.tx() as c:
        c.execute("UPDATE users SET email_verified=true WHERE id=%s", (use_token(c, body.token, "verify"),))
    return {"ok": True}


@router.post("/resend", status_code=202)
def resend(background: BackgroundTasks, user=Depends(current_user)):
    throttle(("resend", user["id"]))
    if not user["email_verified"]:
        send_verification(user, background)
    return {"ok": True}


@router.post("/unsubscribe")
def unsubscribe(body: Token):
    uid = mailer.read_unsubscribe_token(body.token)
    if not uid:
        raise HTTPException(422, "This unsubscribe link is not valid")
    db.q("UPDATE users SET digest=false WHERE id=%s", (uid,))
    return {"ok": True}


@router.post("/register", status_code=201)
def register(body: Register, request: Request, response: Response, background: BackgroundTasks):
    throttle(("register", request.client.host if request.client else "?"), 20)
    problem = validate_password(body.password)
    if problem:
        raise HTTPException(422, problem)
    user = db.one("""INSERT INTO users(name,email,password_hash) VALUES (%s,%s,%s)
                     ON CONFLICT ((lower(email))) DO NOTHING RETURNING *""",
                  (body.name.strip(), body.email.lower(), hash_password(body.password)))
    if not user:
        raise HTTPException(409, "An account with this email already exists")
    set_session(response, user)
    send_verification(user, background)
    return public_user(user)


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    key = (request.client.host if request.client else "?", body.email.lower())
    bucket, now = _failures[key], time.time()
    while bucket and now - bucket[0] > 900:
        bucket.popleft()
    if len(bucket) >= 8:
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")
    user = db.one("SELECT * FROM users WHERE lower(email)=lower(%s)", (body.email,))
    ok = check_password(body.password, user["password_hash"] if user else _DUMMY)
    if not user or not ok:
        bucket.append(now)
        raise HTTPException(401, "Incorrect email or password")
    if user["status"] != "active":
        raise HTTPException(403, f"This account is {user['status']}")
    bucket.clear()
    db.q("UPDATE users SET last_active_at=now() WHERE id=%s", (user["id"],))
    if user["role"] == "admin":
        db.q("INSERT INTO audit_logs(admin_id,action,entity_type,entity_id) VALUES (%s,'admin.login','user',%s)",
             (user["id"], str(user["id"])))
    set_session(response, user)
    return public_user(user)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user=Depends(current_user)):
    return public_user(user)
