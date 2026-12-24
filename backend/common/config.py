import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"


def _load_env():
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


_load_env()


def env(name, default=None, required=False):
    v = os.environ.get(name) or default
    if required and not v:
        raise RuntimeError(f"Missing environment variable {name} (see .env.example)")
    return v


def secret(name):
    v = env(name, required=True)
    if len(v) < 32:
        raise RuntimeError(f"{name} must be at least 32 characters")
    return v


PORTS = {"gateway": 8000, "collector": 8001, "dedup": 8002, "classifier": 8003, "recommender": 8004}


def service_url(name):
    return env(f"{name.upper()}_URL", f"http://127.0.0.1:{PORTS[name]}")


def model_dir():
    return Path(env("MODEL_DIR", str(BACKEND / "models")))
