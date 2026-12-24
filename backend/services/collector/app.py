import threading
import time
from contextlib import asynccontextmanager

from common import db
from common.config import env
from common.rpc import Dispatcher

from . import cleanup, collect, jobs

rpc = Dispatcher("collector")
_wake, _stop = threading.Event(), threading.Event()
_state = {"last_loop": 0.0, "busy": False, "cleaned": 0.0}


def worker():
    # Jobs that were running when the service stopped are marked failed so they can be retried.
    db.q("UPDATE jobs SET status='failed', error='Interrupted by service restart', finished_at=now() WHERE status='running'")
    while not _stop.is_set():
        try:
            _state["last_loop"] = time.time()
            if time.time() - _state["cleaned"] > 3600:
                _state["cleaned"] = time.time()
                cleanup.run()
            jobs.schedule_due()
            _state["busy"] = True
            while jobs.run_next() and not _stop.is_set():
                pass
        except Exception as e:
            db.log_error("collector", f"worker: {e}")
        finally:
            _state["busy"] = False
        # A longer pause lets a serverless database sleep; admin actions still wake the worker at once.
        _wake.wait(int(env("WORKER_POLL_SECONDS", "10")))
        _wake.clear()


@asynccontextmanager
async def lifespan(app):
    t = threading.Thread(target=worker, daemon=True)
    t.start()
    yield
    _stop.set()
    _wake.set()


@rpc.method
def wake():
    _wake.set()
    return True


@rpc.method
def test_feed(url):
    return collect.test_feed(url)


rpc.methods["health"] = lambda: {
    "status": "ok", "service": "collector", "worker_busy": _state["busy"],
    "queued_jobs": db.val("SELECT count(*) FROM jobs WHERE status='queued'")}
app = rpc.app(lifespan)
