"""Website test history, local browser isolation and GitHub Actions coordination."""
from __future__ import annotations

import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import psutil
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import github_actions
from .vm_drivers import HIDDEN, child_environment
from .vm_store import data_dir, now
from .webcheck import BROWSERS, Check, Evidence, Probe, Target

router = APIRouter(prefix="/web", tags=["website testing"])
pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="website")
lock = threading.Lock()
active = set()
worker = (os.getpid(), psutil.Process().create_time())
DEFAULT_REPO = "saujanyag676-stack/OmniOS"
REPOSITORY = r"^[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}$"


class WebsiteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check: Check
    targets: list[Target] = Field(min_length=1, max_length=3)
    repository: str = Field(default=DEFAULT_REPO, pattern=REPOSITORY)
    public_consent: bool = False

    @model_validator(mode="after")
    def validate_targets(self):
        if len(set(self.targets)) != len(self.targets):
            raise ValueError("Select each target once.")
        if "windows" in self.targets and os.name != "nt":
            raise ValueError("Windows checks require the local Windows desktop.")
        if any(target != "windows" for target in self.targets):
            self.check.require_public()
            if not self.public_consent:
                raise ValueError("Confirm that the URL, text, and results can be public on GitHub.")
        return self


@contextmanager
def database():
    with closing(sqlite3.connect(data_dir() / "websites.sqlite3", timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created TEXT, status TEXT, payload TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS screenshots(id TEXT, target TEXT, png BLOB, PRIMARY KEY(id,target))")
        db.execute("CREATE TABLE IF NOT EXISTS workers(id TEXT PRIMARY KEY, pid INTEGER, started REAL)")
        yield db


def report_ready(run):
    targets = run["targets"]
    results = run["results"]
    return (bool(targets) and len(targets) == len(results)
            and {r["target"] for r in results} == set(targets)
            and all(r["status"] in ("passed", "failed") for r in results)
            and not run.get("awaiting_workflow", False))


def overall_status(run):
    if not report_ready(run):
        return "running"
    return "passed" if all(r["status"] == "passed" for r in run["results"]) else "failed"


def write_run(db, run):
    run["status"] = overall_status(run)
    if run["status"] != "running":
        db.execute("DELETE FROM workers WHERE id=?", (run["id"],))
    db.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?,?)",
               (run["id"], run["created_at"], run["status"], json.dumps(run)))


def store(run, image=None, target=None):
    with database() as db:
        if image is not None:
            db.execute("INSERT OR REPLACE INTO screenshots VALUES(?,?,?)", (run["id"], target, image))
        write_run(db, run)


def pending(result):
    return result["status"] in ("queued", "running")


def fail(result, message):
    result.update(status="failed", failures=[str(message)[:600]])


def record(run, result, evidence, image):
    result.update(evidence.model_dump(exclude={"run_id"}))
    store(run, image, result["target"])


def local_probe(probe):
    command = [sys.executable, "--web-check"] if getattr(sys, "frozen", False) else [
        sys.executable, str(Path(__file__).resolve().parents[1] / "service.py"), "--web-check"]
    env = child_environment()
    env.pop("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", None)
    env.pop("GITHUB_ACTIONS", None)
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    with tempfile.TemporaryDirectory(prefix="omnios-browser-") as temp:
        child = subprocess.run(command, cwd=temp, env=env, input=probe.model_dump_json().encode("utf-8"),
                               capture_output=True, timeout=85, creationflags=HIDDEN)
        report = Path(temp) / "website-result"
        if child.returncode not in (0, 1) or not (report / "result.json").is_file():
            raise ValueError("The browser runner could not start. Check that Microsoft Edge is installed.")
        evidence = Evidence.model_validate_json((report / "result.json").read_bytes())
        image = (report / "screen.png").read_bytes() if evidence.screenshot else None
        return evidence, image


def sync_remote(run):
    repo = run["repository"]
    results = [r for r in run["results"] if r["target"] != "windows" and pending(r)]
    if not results and not run.get("awaiting_workflow"):
        return
    if not run["dispatched"]:
        # Persist the intent before dispatch. A restart must look up the same run, never submit it twice.
        run["dispatched"] = True
        run["awaiting_workflow"] = True
        store(run)
        run["workflow_id"] = github_actions.dispatch(repo, run)
        store(run)
    deadline = time.monotonic() + 900
    failures = 0
    while run.get("awaiting_workflow") or any(pending(r) for r in results):
        if time.monotonic() >= deadline and not run["workflow_id"]:
            raise ValueError("GitHub did not return a workflow ID. Check Actions before starting another run.")
        try:
            if not run["workflow_id"]:
                run["workflow_id"] = github_actions.find_run(repo, run["id"])
                if not run["workflow_id"]:
                    time.sleep(4)
                    continue
                store(run)
            complete, states, artifacts = github_actions.progress(repo, run["workflow_id"])
            failures = 0
            run.pop("sync_error", None)
        except (OSError, ValueError, KeyError) as exc:
            failures += 1
            if failures >= 3:
                # Losing contact with GitHub does not make a running test a failed test.
                run["sync_error"] = f"Waiting for GitHub Actions. Retrying in 30 seconds. {exc}"
                store(run)
            time.sleep(30 if failures >= 3 else 6)
            continue
        for result in results:
            if not pending(result):
                continue
            target = result["target"]
            item = artifacts.get(f"omnios-{run['id']}-{target}")
            if item:
                try:
                    record(run, result, *github_actions.artifact(repo, item, run["id"], target))
                except Exception as exc:
                    fail(result, f"Cannot import {target} results. {exc}")
            elif complete:
                fail(result, "The workflow finished without a report. Inspect the GitHub job for setup errors.")
            elif states.get(target) == "in_progress":
                result["status"] = "running"
        run["awaiting_workflow"] = not complete
        store(run)
        if not complete:
            time.sleep(7)


def execute(run, resume=False):
    try:
        for result in run["results"]:
            if result["target"] == "windows" and pending(result):
                if resume:
                    fail(result, "The desktop closed before Windows testing finished. Start a new run.")
                    continue
                result["status"] = "running"
                store(run)
                try:
                    probe = Probe(**run["check"], run_id=run["id"], target="windows")
                    record(run, result, *local_probe(probe))
                except Exception as exc:
                    fail(result, f"Windows browser check failed. {exc}")
                    store(run)
        if resume and not run["dispatched"]:
            for result in run["results"]:
                if pending(result):
                    fail(result, "The desktop closed before dispatch. Start a new run.")
        else:
            sync_remote(run)
    except Exception as exc:
        for result in run["results"]:
            if pending(result):
                fail(result, f"Remote check failed. {exc}")
        run["awaiting_workflow"] = False
    finally:
        try:
            store(run)
        finally:
            with lock:
                active.discard(run["id"])


def worker_alive(owner):
    if not owner:
        return False
    pid, started = owner
    try:
        return psutil.Process(pid).create_time() == started
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return True


def schedule(run, resume=False):
    with lock:
        if run["id"] in active:
            return
        if len(active) >= 4:
            if resume:
                return
            raise HTTPException(429, "Four website checks are in progress. Wait for one to finish.")
        with database() as db:
            # A history request may hold an old snapshot or come from a second desktop process.
            # Claim the latest row and its worker identity in one transaction.
            db.execute("BEGIN IMMEDIATE")
            if resume:
                row = db.execute("SELECT payload FROM runs WHERE id=? AND status='running'",
                                 (run["id"],)).fetchone()
                if not row:
                    return
                owner = db.execute("SELECT pid,started FROM workers WHERE id=?", (run["id"],)).fetchone()
                if worker_alive(owner):
                    return
                run = json.loads(row[0])
            else:
                write_run(db, run)
            db.execute("INSERT OR REPLACE INTO workers VALUES(?,?,?)", (run["id"], *worker))
        active.add(run["id"])
    pool.submit(execute, run, resume)


@router.get("/settings")
def settings():
    return {"windows": os.name == "nt", "github_cli": bool(github_actions.cli()),
            "repository": os.environ.get("OMNIOS_GITHUB_REPO", DEFAULT_REPO)}


@router.post("/runs", status_code=202)
def start_run(request: WebsiteRequest):
    if any(target != "windows" for target in request.targets) and not github_actions.cli():
        raise HTTPException(409, "Install GitHub CLI and sign in with gh auth login for remote testing.")
    run = {"id": uuid.uuid4().hex, "created_at": now(), "check": request.check.model_dump(),
           "targets": request.targets, "repository": request.repository, "workflow_id": None,
           "dispatched": False, "awaiting_workflow": False, "status": "queued",
           "results": [{"target": target, "browser": BROWSERS[target], "status": "queued",
                        "screenshot": False, "failures": [], "log": []} for target in request.targets]}
    schedule(run)
    return {"id": run["id"]}


@router.get("/runs")
def history():
    with database() as db:
        rows = db.execute("SELECT payload FROM runs ORDER BY created DESC LIMIT 50").fetchall()
    runs = [json.loads(value) for value, in rows]
    for run in runs:
        run["status"] = overall_status(run)
        if run["status"] == "running":
            schedule(run, resume=True)
    return [{"id": run["id"], "url": run["check"]["url"], "created_at": run["created_at"],
             "status": run["status"], "targets": run["targets"]} for run in runs]


def snapshot(db, run_id, include_images=False):
    """Read status and screenshot availability from one committed version of the run."""
    db.execute("BEGIN")
    row = db.execute("SELECT payload FROM runs WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Website check not found.")
    run = json.loads(row[0])
    run["status"] = overall_status(run)
    images = {}
    if report_ready(run):
        columns = "target,png" if include_images else "target,length(png)"
        images = dict(db.execute(f"SELECT {columns} FROM screenshots WHERE id=?", (run_id,)))
    run["report_ready"] = report_ready(run) and all(
        not r["screenshot"] or images.get(r["target"]) for r in run["results"]
    )
    return run, images


@router.get("/runs/{run_id}")
def detail(run_id: str):
    with database() as db:
        run, _ = snapshot(db, run_id)
    if run["status"] == "running":
        schedule(run, resume=True)
    return run


@router.get("/runs/{run_id}/{target}/screen")
def screenshot(run_id: str, target: Target):
    with database() as db:
        row = db.execute("SELECT png FROM screenshots WHERE id=? AND target=?", (run_id, target)).fetchone()
    if not row:
        raise HTTPException(404, "No screenshot was recorded.")
    return Response(row[0], media_type="image/png")


@router.get("/runs/{run_id}/report")
def export_report(run_id: str):
    output = io.BytesIO()
    with database() as db:
        run, images = snapshot(db, run_id, include_images=True)
    if not run["report_ready"]:
        raise HTTPException(409, "Wait for all targets and their results before exporting.")
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("report.json", json.dumps(run, indent=2, ensure_ascii=False))
        for result in run["results"]:
            if result["screenshot"]:
                target = result["target"]
                archive.writestr(target + ".png", images[target])
    return Response(output.getvalue(), media_type="application/zip")
