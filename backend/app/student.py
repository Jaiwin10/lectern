"""The students' server: the quiz page and nothing else.

It listens on its own port, on the local network, and only after a teacher opens a quiz for phones.
./start.sh runs it inside the main process. On servers it can run by itself:
    uvicorn app.student:app --host 0.0.0.0 --port 8421      (with STUDENT_PORT=0 for the main app)
"""

from __future__ import annotations

import logging
import socket
import threading
import time

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import phones, privacy
from .config import ROOT, settings
from .scope import acting_for

log = logging.getLogger("lectern.student")
DIST = ROOT / "frontend" / "dist"
MAX_BODY = 8_000

app = FastAPI(title="Lectern quiz", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(phones.join)
app.include_router(privacy.router)  # before the page that takes any word as a quiz code


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "POST"):
        return JSONResponse({"detail": "Not allowed."}, 405)
    if request.method == "POST" and not (request.headers.get("content-length", "").isdigit() and int(request.headers["content-length"]) <= MAX_BODY):
        return JSONResponse({"detail": "Too large."}, 413)
    with acting_for(None):  # phones have no account; the quiz's own code decides what they may see
        response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; frame-ancestors 'none'"
    )
    return response


if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/", include_in_schema=False)
@app.get("/{code}", include_in_schema=False)
def page(code: str = "") -> Response:
    if not (DIST / "join.html").exists():
        return JSONResponse({"detail": "The interface hasn't been built yet. Run ./start.sh."}, 503)
    return FileResponse(DIST / "join.html", headers={"Cache-Control": "no-cache"})


# ---------------------------------------------------------------- running inside the main process

_lock = threading.Lock()
_server: uvicorn.Server | None = None


def start() -> None:
    """Listen for phones if we don't already. Raises OSError when the port is taken."""
    global _server
    if not settings.student_port:
        return  # runs as its own service
    with _lock:
        if _server is not None and not _server.should_exit:
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", settings.student_port))
        except OSError:
            sock.close()
            raise
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False, limit_concurrency=400))
        threading.Thread(target=server.run, kwargs={"sockets": [sock]}, name="students", daemon=True).start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.02)
        _server = server
        log.info("listening for students on port %s", settings.student_port)


def stop() -> None:
    global _server
    with _lock:
        if _server is not None:
            _server.should_exit = True
            _server = None


def resume() -> None:
    """After a restart, keep serving a quiz that was open."""
    try:
        if phones.any_open():
            start()
    except OSError as exc:
        log.warning("can't listen for students: %s", exc)
