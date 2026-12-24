import datetime as dt

import bcrypt
import jwt

from .config import secret

SESSION_HOURS = 12


def validate_password(pw):
    if len(pw) < 10:
        return "Password must be at least 10 characters"
    if len(pw.encode()) > 72:
        return "Password must be at most 72 bytes"
    if pw.isalpha() or pw.isdigit():
        return "Password must mix letters with numbers or symbols"


def hash_password(pw):
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def check_password(pw, hashed):
    return len(pw.encode()) <= 72 and bcrypt.checkpw(pw.encode(), hashed.encode())


def make_token(user):
    now = dt.datetime.now(dt.timezone.utc)
    return jwt.encode({"sub": str(user["id"]), "tv": user["token_version"], "iat": now,
                       "exp": now + dt.timedelta(hours=SESSION_HOURS)}, secret("JWT_SECRET"), algorithm="HS256")


def read_token(token):
    try:
        return jwt.decode(token, secret("JWT_SECRET"), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
