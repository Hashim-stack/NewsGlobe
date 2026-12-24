from fastapi import Depends, HTTPException, Request

from common import db
from common.security import read_token

COOKIE = "ng_session"


def optional_user(request: Request):
    data = read_token(request.cookies.get(COOKIE, ""))
    if not data:
        return None
    # Role and status are read from the database on every request; the token is never trusted for them.
    user = db.one("SELECT * FROM users WHERE id=%s", (int(data["sub"]),))
    if not user or user["token_version"] != data["tv"] or user["status"] != "active":
        return None
    db.q("""UPDATE users SET last_active_at=now() WHERE id=%s
            AND (last_active_at IS NULL OR last_active_at < now()-interval '5 minutes')""", (user["id"],))
    return user


def current_user(user=Depends(optional_user)):
    if not user:
        raise HTTPException(401, "Sign in required")
    return user


def admin_user(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator access required")
    return user


def paging(page: int = 1, page_size: int = 20):
    page, page_size = min(max(page, 1), 100_000), min(max(page_size, 1), 100)
    return {"page": page, "page_size": page_size, "limit": page_size, "offset": (page - 1) * page_size}


def paged(items, total, pg):
    return {"items": items, "total": total, "page": pg["page"], "page_size": pg["page_size"]}


def like(s):
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
