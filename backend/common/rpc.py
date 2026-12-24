"""Minimal JSON-RPC 2.0 over HTTP, shared by every internal service."""
import hmac
import itertools
import json

import httpx
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .config import secret, service_url
from .db import log_error

_ids = itertools.count(1)
LOCAL = {}  # tests register dispatchers here to run services in-process


class RPCError(Exception):
    def __init__(self, message, code=-32000):
        super().__init__(message)
        self.code = code


class Dispatcher:
    def __init__(self, name):
        self.name = name
        self.methods = {"health": lambda: {"status": "ok", "service": name}}

    def method(self, fn):
        self.methods[fn.__name__] = fn
        return fn

    def dispatch(self, body):
        rid = body.get("id") if isinstance(body, dict) else None

        def err(code, message):
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}

        if not isinstance(body, dict) or body.get("jsonrpc") != "2.0" or "method" not in body:
            return err(-32600, "Invalid request")
        fn = self.methods.get(body["method"])
        if not fn:
            return err(-32601, "Method not found")
        try:
            return {"jsonrpc": "2.0", "id": rid, "result": fn(**(body.get("params") or {}))}
        except RPCError as e:
            return err(e.code, str(e))
        except TypeError as e:
            return err(-32602, f"Invalid params: {e}")
        except Exception as e:
            log_error(self.name, f"{body['method']}: {type(e).__name__}: {e}")
            return err(-32603, f"{type(e).__name__}: {e}")

    def app(self, lifespan=None):
        app = FastAPI(title=self.name, lifespan=lifespan, docs_url=None, redoc_url=None)

        @app.post("/rpc")
        async def rpc(request: Request):
            if not hmac.compare_digest(request.headers.get("x-rpc-token", ""), secret("RPC_TOKEN")):
                return JSONResponse({"error": "unauthorized"}, status_code=401)
            try:
                body = await request.json()
            except ValueError:
                return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            return await run_in_threadpool(self.dispatch, body)

        @app.get("/health")
        def health():
            return self.methods["health"]()

        return app


def call(service, method, timeout=30, **params):
    body = {"jsonrpc": "2.0", "id": next(_ids), "method": method, "params": params}
    if service in LOCAL:
        data = json.loads(json.dumps(LOCAL[service].dispatch(body)))
    else:
        try:
            r = httpx.post(f"{service_url(service)}/rpc", json=body, timeout=timeout,
                           headers={"x-rpc-token": secret("RPC_TOKEN")})
            r.raise_for_status()
            data = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise RPCError(f"{service} service unreachable: {type(e).__name__}")
    if "error" in data:
        raise RPCError(data["error"]["message"], data["error"]["code"])
    return data["result"]
