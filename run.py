"""Lokaal testen zonder Docker: start backend (uvicorn) en frontend (vite dev) samen.

Gebruik: python run.py   (Ctrl+C stopt beide)
Backend: http://127.0.0.1:8080/docs  Frontend: http://localhost:5173
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values  # komt mee met uvicorn[standard]

root = Path(__file__).parent
frontend = root / "FrontEnd"
npm = shutil.which("npm") or sys.exit("npm niet gevonden: installeer Node.js 22+")

if not (frontend / "node_modules").exists():
    subprocess.run([npm, "ci"], cwd=frontend, check=True)

backend_cmd = [sys.executable, "-m", "uvicorn", "app:app", "--reload", "--port", "8080"]
# Zelf in de omgeving zetten: met --reload kwam --env-file op Windows niet aan in het werkproces (lege INFERENCE_HOSTS).
env = {**dotenv_values(root / ".env"), **os.environ} if (root / ".env").exists() else None

procs = [
    subprocess.Popen(backend_cmd, cwd=root, env=env),
    subprocess.Popen([npm, "run", "dev"], cwd=frontend),
]
try:
    for p in procs:
        p.wait()
except KeyboardInterrupt:
    pass
finally:
    for p in procs:
        if sys.platform == "win32":  # terminate() raakt alleen npm.cmd, niet de node-server eronder
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            p.terminate()
