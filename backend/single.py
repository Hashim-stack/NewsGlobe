"""The whole app in one process, for small hosts: uvicorn single:app --host 0.0.0.0 --port $PORT

The services talk through the same JSON-RPC dispatchers, only in memory instead of over HTTP.
On your own computer keep using: python run.py
"""
from contextlib import asynccontextmanager

from common import rpc
from services.classifier.app import register_models, rpc as classifier
from services.collector import app as collector
from services.dedup.app import rpc as dedup
from services.gateway.app import app
from services.recommender.app import rpc as recommender

rpc.LOCAL.update(classifier=classifier, collector=collector.rpc, dedup=dedup, recommender=recommender)

_gateway = app.router.lifespan_context


@asynccontextmanager
async def lifespan(application):
    register_models()
    async with _gateway(application), collector.lifespan(application):
        yield


app.router.lifespan_context = lifespan
