"""Local test history and background jobs. No project code runs on the host."""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
import paramiko
import psutil

from .guest import RunRequest, build_archive, host_path, run_in_guest
from .vm_store import data_dir

router = APIRouter(tags=["testing"])
logger = logging.getLogger(__name__)
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="guest-test")
_slots = threading.BoundedSemaphore(4)
_init_lock = threading.Lock()
_initialized: set[Path] = set()
_worker_started = psutil.Process().create_time()


def _db_path() -> Path:
    path = data_dir() / "testing.sqlite3"
    with _init_lock:
        if path not in _initialized:
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created TEXT, status TEXT, payload TEXT)")
                db.execute("CREATE TABLE IF NOT EXISTS workers(run_id TEXT PRIMARY KEY, pid INTEGER, started REAL)")
                db.execute("BEGIN IMMEDIATE")
                rows = db.execute("SELECT id,payload,pid,started FROM runs LEFT JOIN workers ON id=run_id "
                                  "WHERE status IN ('queued','running')").fetchall()
                for run_id, payload, pid, started in rows:
                    try:
                        if pid and psutil.Process(pid).create_time() == started:
                            continue
                    except psutil.NoSuchProcess:
                        pass
                    except psutil.AccessDenied:
                        continue
                    run = json.loads(payload)
                    run["status"] = "interrupted"
                    for result in run["results"]:
                        if result["status"] in ("queued", "running"):
                            result.update(status="interrupted", error="The local service stopped before completion.")
                    db.execute("UPDATE runs SET status=?,payload=? WHERE id=?",
                               (run["status"], json.dumps(run), run_id))
                    db.execute("DELETE FROM workers WHERE run_id=?", (run_id,))
            _initialized.add(path)
    return path


def _save(run: dict) -> None:
    with closing(sqlite3.connect(_db_path(), timeout=8)) as db, db:
        db.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?)",
                   (run["id"], run["created_at"], run["status"], json.dumps(run)))
        if run["status"] in ("running", "queued"):
            db.execute("INSERT OR REPLACE INTO workers VALUES (?,?,?)", (run["id"], os.getpid(), _worker_started))
        else:
            db.execute("DELETE FROM workers WHERE run_id=?", (run["id"],))


def _environment(env_id: str):
    from .engine import get_environment
    return get_environment(env_id)


def _error(exc: Exception) -> str:
    if isinstance(exc, paramiko.PasswordRequiredException):
        return "Unlock this key in your local SSH agent with ssh-add, then select its .pub file."
    if isinstance(exc, paramiko.AuthenticationException):
        return "SSH authentication failed. Check the guest username and its authorized public key."
    if isinstance(exc, paramiko.ssh_exception.NoValidConnectionsError):
        return "Guest SSH is unreachable. Start sshd in the VM and check its loopback port forwarding."
    if isinstance(exc, HTTPException):
        return str(exc.detail)
    return str(exc)[:1200] or type(exc).__name__


def _failure_names(log: str) -> list[str]:
    # Pytest -q, Node's TAP, and npm's spec reporter each have stable failure prefixes.
    markers = re.findall(r"(?m)^(?:FAILED\s+|not ok\s+\d+\s*(?:-\s*)?|[✖×]\s+)([^\n]+)", log)
    return list(dict.fromkeys(s[:400] for s in markers))[:40]


def _run(request: RunRequest, run: dict) -> None:
    try:
        run["status"] = "running"
        _save(run)
        with tempfile.TemporaryDirectory(prefix="omnios-test-") as temp:
            archive = None
            if request.source_type == "local":
                archive = Path(temp) / "project.tar.gz"
                build_archive(host_path(request.source), archive, {host_path(t.key_path) for t in request.targets})
            revision = None
            for target, result in zip(request.targets, run["results"]):
                started = time.monotonic()
                result["status"] = "running"
                _save(run)

                def progress(log):
                    result.update(log=log, duration_seconds=round(time.monotonic() - started, 2))
                    _save(run)

                try:
                    outcome = run_in_guest(request, target, _environment(target.environment_id), archive, progress, revision)
                    revision = outcome.revision or revision
                    result.update(status="passed" if outcome.code == 0 else "failed", log=outcome.log,
                                  exit_code=outcome.code, failures=_failure_names(outcome.log), revision=outcome.revision)
                    if outcome.code:
                        result["error"] = ("Guest command timed out or was killed." if outcome.code in (124, 137)
                                           else f"Guest command exited with status {outcome.code}.")
                except Exception as exc:
                    result.update(status="failed", error=_error(exc))
                result["duration_seconds"] = round(time.monotonic() - started, 2)
                _save(run)
        run["status"] = "passed" if all(r["status"] == "passed" for r in run["results"]) else "failed"
    except Exception as exc:
        run["status"] = "failed"
        for result in run["results"]:
            if result["status"] in ("queued", "running"):
                result.update(status="failed", error=_error(exc))
    finally:
        try:
            _save(run)
            logger.info("Guest test run %s finished with status %s", run["id"], run["status"])
        finally:
            _slots.release()


@router.post("/runs", status_code=202)
def create_run(request: RunRequest):
    try:
        if request.source_type == "local":
            project = host_path(request.source)
            if not project.is_dir() or project in (Path(project.anchor), Path.home()):
                raise ValueError("Choose a project directory on this host.")
            name = project.name
        else:
            name = urlsplit(request.source).path.rstrip("/").split("/")[-1].removesuffix(".git")
        results = []
        for target in request.targets:
            key = host_path(target.key_path)
            if not key.is_file() or key.stat().st_size > 64 * 1024:
                raise ValueError("Choose an SSH key file on the host, or a .pub file for a loaded agent key.")
            env = _environment(target.environment_id)
            if env["status"] != "running":
                raise HTTPException(409, f"Start {env['name']} before running tests.")
            results.append({"environment_id": env["id"], "name": env["name"], "os": env.get("os", "Linux"),
                            "status": "queued", "log": "", "error": "", "failures": [], "duration_seconds": 0,
                            "exit_code": None})
    except (OSError, ValueError) as exc:
        raise HTTPException(422, _error(exc)) from exc
    if not _slots.acquire(blocking=False):
        raise HTTPException(429, "Four test runs are already active or waiting. Try again after one finishes.")
    run = {"id": uuid.uuid4().hex, "project": name, "preset": request.preset, "source_type": request.source_type,
           "created_at": datetime.now(timezone.utc).isoformat(), "status": "queued", "results": results}
    try:
        _save(run)
        # Return a stable queued response while the worker mutates its own copy.
        response = json.loads(json.dumps(run))
        _executor.submit(_run, request, run)
        return response
    except Exception:
        _slots.release()
        raise


@router.get("/runs")
def list_runs():
    with closing(sqlite3.connect(_db_path())) as db:
        rows = db.execute("SELECT payload FROM runs ORDER BY created DESC LIMIT 50")
        runs = []
        for (value,) in rows:
            run = json.loads(value)
            for result in run["results"]:
                result["log"] = result["log"][-2048:]
            runs.append(run)
        return runs


@router.get("/runs/{run_id}")
def get_run(run_id: str):
    with closing(sqlite3.connect(_db_path())) as db:
        row = db.execute("SELECT payload FROM runs WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Test run was not found.")
    return json.loads(row[0])


@router.get("/runs/{run_id}/report", response_class=PlainTextResponse)
def report(run_id: str):
    run = get_run(run_id)
    lines = [f"# Test report — {run['project']}", "", f"Run ID: {run['id']}", f"Started: {run['created_at']}",
             f"Preset: {run['preset']}", f"Overall status: {run['status']}"]
    for result in run["results"]:
        lines.extend(["", f"## {result['name']} ({result['os']})", "", f"Status: {result['status']}",
                      f"Duration: {result['duration_seconds']} seconds", f"Exit code: {result['exit_code']}"])
        if result["error"]:
            lines.append(result["error"])
        if result.get("revision"):
            lines.append("Git commit: " + result["revision"])
        if result["failures"]:
            lines.extend(["", "Failed cases", "", *[f"- {case}" for case in result["failures"]]])
        if result["log"]:
            lines.extend(["", *["    " + line for line in result["log"].splitlines()]])
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="omnios-{run["id"]}.md"'})
