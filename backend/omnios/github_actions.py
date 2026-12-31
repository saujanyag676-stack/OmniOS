"""Dispatch the public, read-only website workflow using the user's GitHub CLI login."""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
from pathlib import Path
from zipfile import ZipFile

from .vm_drivers import HIDDEN, child_environment
from .webcheck import MAX_SCREENSHOT, Check, Evidence

WORKFLOW = "website.yml"
MAX_REPORT = 64 * 1024


def cli():
    path = shutil.which("gh")
    if not path and os.name == "nt":
        candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "GitHub CLI" / "gh.exe"
        if candidate.is_file():
            path = str(candidate)
    return path if path and Path(path).is_absolute() else None


def call(endpoint, body=None):
    executable = cli()
    if not executable:
        raise ValueError("Install GitHub CLI and sign in with gh auth login to run remote checks.")
    args = [executable, "api", "--hostname", "github.com", "-H", "X-GitHub-Api-Version: 2026-03-10", endpoint]
    env = child_environment()
    env.update(GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", GH_HOST="github.com", NO_COLOR="1")
    env.pop("GH_DEBUG", None)
    if os.environ.get("OMNIOS_GITHUB_TOKEN"):
        env["GH_TOKEN"] = os.environ["OMNIOS_GITHUB_TOKEN"]
    data = None
    if body is not None:
        args.extend(["--method", "POST", "--input", "-"])
        data = json.dumps(body).encode("utf-8")
    try:
        result = subprocess.run(args, input=data, capture_output=True, timeout=45, env=env, creationflags=HIDDEN)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("GitHub CLI did not respond. Check your network and try again.") from exc
    if result.returncode:
        if b"404" in result.stderr:
            raise ValueError("Repository, workflow or report unavailable. Check the public fork and Actions access.")
        raise ValueError("GitHub rejected the request. Sign in with gh auth login and check Actions write access.")
    return result.stdout


def dispatch(repo, run):
    info = json.loads(call(f"repos/{repo}"))
    if info.get("visibility") != "public":
        raise ValueError("Use a public repository with standard GitHub-hosted runners for free testing.")
    platforms = [target for target in run["targets"] if target != "windows"]
    inputs = Check.model_validate(run["check"]).model_dump()
    inputs.update(run_id=run["id"], platforms="both" if len(platforms) == 2 else platforms[0])
    raw = call(f"repos/{repo}/actions/workflows/{WORKFLOW}/dispatches",
               {"ref": info["default_branch"], "inputs": inputs})
    # Older GitHub responses return no body. Only match the unique dispatch name in that case.
    return int(json.loads(raw)["workflow_run_id"]) if raw else None


def find_run(repo, run_id):
    path = f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?event=workflow_dispatch&per_page=30"
    runs = json.loads(call(path))["workflow_runs"]
    return next((int(item["id"]) for item in runs if item["display_title"] == "Website check " + run_id), None)


def progress(repo, workflow_id):
    path = f"repos/{repo}/actions/runs/{workflow_id}"
    run = json.loads(call(path))
    if run.get("path", "").split("@")[0] != ".github/workflows/" + WORKFLOW:
        raise ValueError("Unexpected GitHub workflow.")
    jobs = json.loads(call(path + "/jobs"))["jobs"]
    states = {job["name"]: job["status"] for job in jobs}
    artifacts = json.loads(call(path + "/artifacts"))["artifacts"]
    return run["status"] == "completed", states, {a["name"]: a for a in artifacts}


def read_archive(archive, run_id, target):
    if len(archive) > MAX_SCREENSHOT + MAX_REPORT:
        raise ValueError("Oversized report archive.")
    with ZipFile(io.BytesIO(archive)) as files:
        if len(files.infolist()) > 2 or set(files.namelist()) - {"result.json", "screen.png"}:
            raise ValueError("Unexpected files in the report.")
        if files.getinfo("result.json").file_size > MAX_REPORT:
            raise ValueError("Oversized browser report.")
        result = Evidence.model_validate_json(files.read("result.json"))
        if result.target != target or result.run_id != run_id:
            raise ValueError("Report does not match the requested run and platform.")
        image = None
        if result.screenshot:
            if files.getinfo("screen.png").file_size > MAX_SCREENSHOT:
                raise ValueError("Oversized screenshot.")
            image = files.read("screen.png")
            if not image.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("Invalid screenshot.")
        return result, image


def artifact(repo, item, run_id, target):
    if item["expired"] or item["size_in_bytes"] > MAX_SCREENSHOT + MAX_REPORT:
        raise ValueError("The GitHub report expired or is too large.")
    data = call(f"repos/{repo}/actions/artifacts/{int(item['id'])}/zip")
    if item.get("digest") and "sha256:" + hashlib.sha256(data).hexdigest() != item["digest"]:
        raise ValueError("GitHub report checksum mismatch.")
    return read_archive(data, run_id, target)
