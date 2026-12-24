"""Start all five services, restarting any that exits: python run.py"""
import signal
import subprocess
import sys
import time

from common.config import PORTS, secret

secret("JWT_SECRET"), secret("RPC_TOKEN")


def start(name):
    return subprocess.Popen([sys.executable, "-m", "uvicorn", f"services.{name}.app:app",
                             "--host", "127.0.0.1", "--port", str(PORTS[name])])


procs = {name: start(name) for name in PORTS}


def stop(*_):
    for p in procs.values():
        p.terminate()
    for p in procs.values():
        p.wait()
    sys.exit(0)


signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
print("NewsGlobe running at http://127.0.0.1:8000")
while True:
    time.sleep(5)
    for name, p in procs.items():
        if p.poll() is not None:  # one service failing must not take the others down
            print(f"{name} exited with code {p.returncode}; restarting")
            procs[name] = start(name)
