"""Serves the page and its API. Each visitor gets a private sandbox that starts with sample orders."""

from __future__ import annotations

import hashlib
import re
import shutil
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .api import Api

STATIC = Path(__file__).parent / "static"
MAX_SESSIONS = 100
MAX_FILE = 15_000_000
MAX_SESSION_BYTES = 60_000_000
SESSION = re.compile(r"[a-z0-9]{16,64}")
SHOWN = {"image/jpeg", "image/png", "image/webp", "image/gif", "video/mp4", "video/webm", "video/quicktime"}  # everything else is a download


class Session:
    def __init__(self, api: Api):
        self.api, self.lock, self.used = api, threading.Lock(), 0
        self.dir = Path(tempfile.mkdtemp(prefix="hwnet-web-"))


class Sessions:
    """The most recent visitors. The oldest sandbox makes room for a new one."""

    def __init__(self, make_api):
        self.make_api, self.items, self.lock = make_api, OrderedDict(), threading.Lock()

    def get(self, sid: str) -> Session:
        if not SESSION.fullmatch(sid or ""):
            raise HTTPException(400, "missing session")
        with self.lock:
            if sid not in self.items:
                self.items[sid] = Session(self.make_api())
                while len(self.items) > MAX_SESSIONS:
                    shutil.rmtree(self.items.popitem(last=False)[1].dir, ignore_errors=True)
            self.items.move_to_end(sid)
            return self.items[sid]


def create_app(reader=None, beacon=None, signer=None) -> FastAPI:
    app = FastAPI(title="hwnet marketplace", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(GZipMiddleware, minimum_size=1_000)
    sessions = Sessions(lambda: Api(beacon, signer))

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
        response.headers.setdefault("Cache-Control", "no-cache")
        return response

    @app.get("/api/network")
    def network():
        return reader.status() if reader else {"live": False}

    @app.post("/api/upload")
    async def upload(request: Request, name: str = "file"):
        session = sessions.get(request.headers.get("x-session", ""))
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > MAX_FILE:
                raise HTTPException(413, "Files can be up to 15 MB.")
        with session.lock:
            if session.used + len(data) > MAX_SESSION_BYTES:
                raise HTTPException(413, "This sandbox is full. Reset it to add more files.")
            session.used += len(data)
            kind = request.headers.get("content-type", "").split(";")[0]
            fid = session.api.call("file", {"name": name, "kind": kind, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})["id"]
            (session.dir / fid).write_bytes(data)
        return {"id": fid}

    @app.get("/api/files/{sid}/{fid}")
    def download(sid: str, fid: str):
        session = sessions.get(sid)
        record = session.api.market.files.get(fid)
        path = session.dir / fid
        if record is None or not path.exists():
            raise HTTPException(404, "no such file")
        shown = record["type"] in SHOWN
        return FileResponse(path, media_type=record["type"] if shown else "application/octet-stream", filename=record["name"],
                            content_disposition_type="inline" if shown else "attachment")

    @app.post("/api/{name}")
    async def call(name: str, request: Request):
        session = sessions.get(request.headers.get("x-session", ""))
        if int(request.headers.get("content-length") or 0) > 300_000:
            raise HTTPException(413, "too large")
        args = await request.json()
        if not isinstance(args, dict) or name == "file":
            raise HTTPException(400, "bad request")

        def run():
            with session.lock:
                if name == "reset":
                    for old in session.dir.iterdir():
                        old.unlink()
                    session.used = 0
                return session.api.call(name, args)

        return await run_in_threadpool(run)

    app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app
