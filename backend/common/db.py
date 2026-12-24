import atexit
import time
from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .config import env

_pool = None


def _check(conn):
    # Neon suspends idle computes, so test a connection that has been idle; skip the extra round trip otherwise.
    if time.monotonic() - getattr(conn, "_used_at", 0) > 30:
        ConnectionPool.check_connection(conn)
    conn._used_at = time.monotonic()


def pool():
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            env("DATABASE_URL", required=True), min_size=1, max_size=8, open=True,
            check=_check,
            # prepare_threshold=None keeps Neon's pooled (PgBouncer) endpoint safe.
            kwargs={"row_factory": dict_row, "prepare_threshold": None, "autocommit": True},
        )
        atexit.register(close)
    return _pool


def close():
    global _pool
    if _pool:
        _pool.close()
        _pool = None


@contextmanager
def tx():
    with pool().connection() as conn:
        with conn.transaction():
            yield conn


def q(sql, params=None):
    with pool().connection() as c:  # one statement is its own transaction
        cur = c.execute(sql, params)
        return cur.fetchall() if cur.description else []


def one(sql, params=None):
    rows = q(sql, params)
    return rows[0] if rows else None


def val(sql, params=None):
    row = one(sql, params)
    return next(iter(row.values())) if row else None


def setting(key, default=None):
    row = one("SELECT value FROM settings WHERE key=%s", (key,))
    return row["value"] if row else default


def log_error(service, message, context=None):
    try:
        q("INSERT INTO error_logs(service,message,context) VALUES (%s,%s,%s)",
          (service, str(message)[:2000], Jsonb(context or {})))
    except Exception as e:  # logging must never take a service down
        print(f"[{service}] could not log error: {e}; original: {message}")
