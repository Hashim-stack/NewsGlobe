import threading

from psycopg.types.json import Jsonb

from common import db
from common.config import model_dir
from common.rpc import Dispatcher, RPCError

from . import model as ml

rpc = Dispatcher("classifier")
_lock = threading.Lock()
_loaded = None


def register_models():
    """Record model folders (with their real evaluation results) in the database."""
    import json
    for meta_file in sorted(model_dir().glob("*/meta.json")):
        m = json.loads(meta_file.read_text())
        db.q("INSERT INTO ml_models(version,trained_at,metrics) VALUES (%s,%s,%s) ON CONFLICT (version) DO NOTHING",
             (m["version"], m["trained_at"], Jsonb(m["metrics"])))
    if not db.one("SELECT 1 FROM ml_models WHERE status='active'"):
        db.q("""UPDATE ml_models SET status='active' WHERE id=(SELECT id FROM ml_models ORDER BY trained_at DESC LIMIT 1)""")


def active():
    global _loaded
    row = db.one("SELECT version FROM ml_models WHERE status='active'")
    if not row:
        register_models()
        row = db.one("SELECT version FROM ml_models WHERE status='active'")
    if not row or not (model_dir() / row["version"] / "model.keras").exists():
        raise RPCError("No trained model is available. Run: python -m services.classifier.train")
    with _lock:
        if _loaded is None or _loaded.version != row["version"]:
            _loaded = ml.Classifier(row["version"])
        return _loaded


@rpc.method
def classify(texts):
    clf = active()
    return {"version": clf.version, "results": clf.predict(texts) if texts else []}


@rpc.method
def train(epochs=3, limit=None):
    """Creates a CANDIDATE model. It is only used after an admin activates it."""
    corrections = [(f"{r['title']} {r['summary']}", r["slug"]) for r in db.q(
        """SELECT a.title,a.summary,c.slug FROM articles a JOIN categories c ON c.id=a.category_id
           WHERE a.category_method='manual' AND a.deleted_at IS NULL""")]
    try:
        meta = ml.train(corrections, epochs=epochs, limit=limit)
    except ImportError:
        raise RPCError("Retraining needs TensorFlow, which is not installed on this server. Retrain on your own computer.")
    db.q("INSERT INTO ml_models(version,trained_at,metrics) VALUES (%s,%s,%s)",
         (meta["version"], meta["trained_at"], Jsonb(meta["metrics"])))
    return meta


rpc.methods["health"] = lambda: (
    {"status": "ok", "service": "classifier", "model": db.val("SELECT version FROM ml_models WHERE status='active'")}
    if db.val("SELECT count(*) FROM ml_models WHERE status='active'") else
    {"status": "degraded", "service": "classifier", "detail": "No trained model"})
app = rpc.app()
