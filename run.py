"""Lokaal testen zonder Docker: start backend (uvicorn) en frontend (vite dev) samen.

Gebruik: python run.py   (Ctrl+C stopt beide)
Backend: http://127.0.0.1:8000/docs  Frontend: http://localhost:5173
"""
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).parent
frontend = root / "FrontEnd"
npm = shutil.which("npm") or sys.exit("npm niet gevonden: installeer Node.js 22+")

if not (frontend / "node_modules").exists():
    subprocess.run([npm, "ci"], cwd=frontend, check=True)

backend_cmd = [sys.executable, "-m", "uvicorn", "app:app", "--reload"]
if (root / ".env").exists():
    backend_cmd += ["--env-file", ".env"]

procs = [
    subprocess.Popen(backend_cmd, cwd=root),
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
