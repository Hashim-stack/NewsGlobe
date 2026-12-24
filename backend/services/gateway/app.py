from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from psycopg import DataError
from starlette.exceptions import HTTPException as StarletteHTTPException

from common import db
from common.config import ROOT, env, secret

from . import admin, auth, public

DIST = ROOT / "frontend" / "dist"
CODES = {401: "unauthorized", 403: "forbidden", 404: "not_found", 409: "conflict", 422: "validation_error",
         429: "rate_limited", 503: "service_unavailable"}


@asynccontextmanager
async def lifespan(app):
    secret("JWT_SECRET"), secret("RPC_TOKEN")  # fail fast on missing or weak secrets
    yield


# The interactive API docs describe every endpoint, so they are off unless asked for.
DOCS = env("ENABLE_DOCS") == "1"
app = FastAPI(title="NewsGlobe API Gateway", lifespan=lifespan, docs_url="/docs" if DOCS else None,
              redoc_url=None, openapi_url="/openapi.json" if DOCS else None)
CSP = ("default-src 'self'; img-src 'self' https: data:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
       "script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")


def error(status, message, details=None):
    return JSONResponse({"error": {"code": CODES.get(status, "error"), "message": message, "details": details}}, status)


@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc):
    return error(exc.status_code, str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    if any(e["loc"][0] == "path" for e in exc.errors()):  # e.g. /api/news/abc
        return error(404, "Not found")
    details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return error(422, "; ".join(f"{d['field']}: {d['message']}" for d in details), jsonable_encoder(details))


@app.exception_handler(DataError)
async def data_error(request, exc):  # null characters, numbers too large for the column
    return error(422, "The request contains characters or values that are not allowed")


@app.exception_handler(Exception)
async def server_error(request, exc):
    db.log_error("gateway", f"{request.method} {request.url.path}: {type(exc).__name__}: {exc}")
    return error(500, "Something went wrong on our side")


@app.middleware("http")
async def guard(request: Request, call_next):
    # CSRF: other origins cannot add a custom header without a CORS preflight, and CORS is not enabled.
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "newsglobe":
        return error(403, "Missing X-Requested-With header")
    response = await call_next(request)
    if not DOCS:
        response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


app.include_router(auth.router)
app.include_router(public.router)
app.include_router(admin.router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "gateway"}


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    """Serve the built React app; unknown API paths stay 404."""
    if path.startswith("api/") or not DIST.exists():
        raise HTTPException(404, "Not found")
    file = (DIST / path).resolve()
    return FileResponse(file if file.is_file() and file.is_relative_to(DIST.resolve()) else DIST / "index.html")
