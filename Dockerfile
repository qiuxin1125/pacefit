# syntax=docker/dockerfile:1
FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PACEFIT_DATA_DIR=/tmp/pacefit-demo
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY frontend frontend
COPY <<'PY' demo_app.py
from contextvars import ContextVar
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import time

from fastapi import Request
from fastapi.responses import JSONResponse

from backend.app import db
from backend.app.main import app

COOKIE = "pacefit_demo"
SESSION_LIFETIME = 6 * 60 * 60
MAX_SESSIONS = 128
session_database: ContextVar[Path | None] = ContextVar("demo_database", default=None)
connect_default = db.connect


def connect():
    path = session_database.get()
    if path is None:
        return connect_default()
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


db.connect = connect


@app.middleware("http")
async def demo_session(request: Request, call_next):
    if request.url.path != "/" and not request.url.path.startswith("/api/"):
        return await call_next(request)
    content_length = request.headers.get("content-length", "0")
    if not content_length.isdecimal() or int(content_length) > 256_000:
        return JSONResponse({"detail": "示例输入请小于 256 KB。"}, status_code=413)
    token = request.cookies.get(COOKIE, "")
    root = db.DATA_DIR / "sessions"
    root.mkdir(exist_ok=True)
    now = time.time()
    for path in root.glob("*.db"):
        if now - path.stat().st_mtime > SESSION_LIFETIME:
            path.unlink(missing_ok=True)
    previous = root / (token + ".db") if re.fullmatch(r"[a-f0-9]{32}", token) else None
    fresh = previous is None or not previous.is_file()
    if fresh:
        if sum(1 for _ in root.glob("*.db")) >= MAX_SESSIONS:
            return JSONResponse({"detail": "演示席位暂满，请稍后再试。"}, status_code=503)
        token = secrets.token_hex(16)
        previous = root / (token + ".db")
        shutil.copyfile(db.DB_PATH, previous)
    scope = session_database.set(previous)
    try:
        response = await call_next(request)
    finally:
        session_database.reset(scope)
    response.headers["Cache-Control"] = "no-store"
    if fresh:
        response.set_cookie(COOKIE, token, max_age=SESSION_LIFETIME,
                            httponly=True, secure=True, samesite="lax")
    return response
PY
USER 10001
CMD ["sh", "-c", "exec uvicorn demo_app:app --host 0.0.0.0 --port \"${PORT:-10000}\""]
