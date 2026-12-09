"""Ejecutar con el Python de backend, Docker y las dependencias frontend instaladas."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


class AngularFiles(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            if error.status_code == 404 and "." not in path and not path.startswith("api/"):
                return FileResponse(Path(self.directory) / "index.html")
            raise


def verify(directory, db_port):
    sys.path.insert(0, str(BACKEND))
    from app.modulos.autenticacion import router as auth
    from app.main import create_app

    accounts = {}
    password = secrets.token_urlsafe()
    for name in ("docente", "alumna", "alumno"):
        salt = secrets.token_bytes(16)
        digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
        accounts[name + "@example.org"] = dict(
            salt=salt.hex(), hash=digest.hex(), group="G3",
            identity=dict(nombre=name, apellido="Piloto", rol="teacher" if name == "docente" else "student"),
        )
    auth.ACCOUNT_FILE = directory / "accounts.json"
    auth.ACCOUNT_FILE.write_text(json.dumps(accounts))
    os.environ["DATABASE_URL"] = f"postgresql+psycopg://postgres:{os.environ['POSTGRES_PASSWORD']}@127.0.0.1:{db_port}/postgres"
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)
    app = create_app()
    app.mount("/", AngularFiles(directory=FRONTEND / "dist/prototipo/browser"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                if not thread.is_alive():
                    raise RuntimeError("La API temporal no inició")
                time.sleep(0.1)
            env = dict(os.environ, E2E_BASE_URL=f"http://127.0.0.1:{sock.getsockname()[1]}", E2E_PILOT_PASSWORD=password)
            subprocess.run([npm, "run", "test:e2e", "--", "cuentas-piloto.spec.ts", "--reporter=list", "--trace=off", "--output", str(directory / "playwright")], cwd=FRONTEND, env=env, check=True)
        finally:
            server.should_exit = True
            thread.join(10)


def main():
    name = "tutoria-pilot-" + uuid4().hex[:12]
    os.environ["POSTGRES_PASSWORD"] = secrets.token_urlsafe()
    subprocess.run(["docker", "run", "--rm", "-d", "--name", name, "--tmpfs", "/var/lib/postgresql/data",
                    "-p", "127.0.0.1::5432", "-e", "POSTGRES_PASSWORD", "pgvector/pgvector:0.8.2-pg17-bookworm"], check=True)
    try:
        for _ in range(60):
            if subprocess.run(["docker", "exec", name, "pg_isready", "-h", "localhost"], capture_output=True).returncode == 0:
                break
            time.sleep(1)
        port = subprocess.check_output(["docker", "port", name, "5432/tcp"], text=True).strip().split(":")[-1]
        with tempfile.TemporaryDirectory() as tmp:
            verify(Path(tmp), port)
    finally:
        subprocess.run(["docker", "stop", name], check=True)


if __name__ == "__main__":
    main()
