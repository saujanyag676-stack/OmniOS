"""Authenticated HTTP boundary and bounded host telemetry."""
import asyncio
import hmac
import time
from collections import deque
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone

import psutil
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import assistant, engine, testing, websites

ORIGINS = {"tauri://localhost", "http://tauri.localhost", "https://tauri.localhost",
           "http://localhost:5173", "http://127.0.0.1:5173"}


def create_app(token: str) -> FastAPI:
    if len(token) < 32:
        raise ValueError("A private session token of at least 32 characters is required")
    samples = deque(maxlen=301)
    issues = deque(maxlen=20)

    async def sample_host():
        psutil.cpu_percent()
        while True:
            await asyncio.sleep(1)
            samples.append({"at": round(time.time()), "cpu": psutil.cpu_percent(),
                            "memory": psutil.virtual_memory().percent})

    @asynccontextmanager
    async def lifetime(_app):
        task = asyncio.create_task(sample_host())
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    app = FastAPI(title="OmniOS Workspace API", version="0.2.1", lifespan=lifetime,
                  openapi_url="/api/openapi.json", docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def private_session(request: Request, call_next):
        host = request.url.hostname
        if host not in {"localhost", "127.0.0.1", "tauri.localhost", "testserver"}:
            return JSONResponse({"detail": "Unsupported host"}, status_code=403)
        auth = request.headers.get("authorization", "")
        if not hmac.compare_digest(auth.encode(), ("Bearer " + token).encode()):
            return JSONResponse({"detail": "Workspace session has expired. Restart OmniOS."}, status_code=401)
        response = await call_next(request)
        if request.method != "GET" and response.status_code >= 400:
            issues.appendleft({"at": datetime.now(timezone.utc).isoformat(), "path": request.url.path,
                               "method": request.method, "status": response.status_code})
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    app.add_middleware(CORSMiddleware, allow_origins=list(ORIGINS),
                       allow_methods=["GET", "POST", "DELETE", "PUT", "PATCH"],
                       allow_headers=["Authorization", "Content-Type","X-OmniOS-Client"])
    for module in (engine, testing, assistant, websites):
        app.include_router(module.router, prefix="/api")

    @app.get("/api/health")
    def health():
        return {"status": "online", "version": app.version}

    @app.get("/api/telemetry")
    async def telemetry():
        return {"samples": list(samples), "errors": list(issues)}

    base_schema = app.openapi

    def session_schema():
        schema = base_schema()
        schemes = schema.setdefault("components", {}).setdefault("securitySchemes", {})
        schemes["workspaceSession"] = {
            "type": "http",
            "scheme": "bearer",
            "description": "Private credential issued to the desktop process for this launch.",
        }
        schema["security"] = [{"workspaceSession": []}]
        return schema

    app.openapi = session_schema
    return app
