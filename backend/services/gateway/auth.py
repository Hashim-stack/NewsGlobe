import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator

from common import db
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
                              "newspaper_view", "created_at", "languages")}


def set_session(response, user):
    response.set_cookie(COOKIE, make_token(user), max_age=SESSION_HOURS * 3600, httponly=True, samesite="lax",
                        secure=env("COOKIE_SECURE") == "true", path="/")


def throttle(key, limit=4):
    bucket, now = _failures[key], time.time()
    while bucket and now - bucket[0] > 900:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(429, "Too many requests. Try again in 15 minutes.")
    bucket.append(now)


@router.post("/register", status_code=201)
def register(body: Register, request: Request, response: Response):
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
