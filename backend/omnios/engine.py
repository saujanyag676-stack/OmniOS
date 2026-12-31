"""VM lifecycle, host budgets, and engine-backed offline snapshots."""
import base64
import logging
import os
import platform
import re
import shutil
import socket
import threading
import time
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from typing import Literal

import psutil
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import vm_images
from .vm_drivers import DRIVERS, SUPPORTED
from .vm_store import LOCK, data_dir, mutation, now, record, records, save_json, vm_dir

router = APIRouter()
router.include_router(vm_images.router)
log = logging.getLogger(__name__)
GIB = 1024 ** 3
MIB = 1024 ** 2
NAME = r"^[A-Za-z0-9][A-Za-z0-9 _.()-]{0,47}$"


class EnvironmentSpec(BaseModel):
    name: str = Field(pattern=NAME)
    engine: Literal["qemu", "virtualbox"] = "qemu"
    image_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    cpu: int = Field(ge=1, le=256)
    memory_mb: int = Field(ge=256, le=1024 * 1024)
    disk_gb: int = Field(ge=1, le=4096)


class SnapshotSpec(BaseModel):
    name: str = Field(pattern=NAME)


class Installer(BaseModel):
    attached: bool


def state(env):
    adapter = DRIVERS[env["engine"]]
    if not env.get("ready", True) or not adapter.installed():
        return "unavailable", None
    try:
        return adapter.state(env)
    except (HTTPException, psutil.Error, OSError):
        return "unavailable", None


def disk_bytes(env):
    return sum(p.stat().st_size for p in vm_dir(env["id"]).rglob("*") if p.suffix.lower() in {".qcow2", ".vdi"} and p.is_file())


_samples = {}
_sample_lock = threading.Lock()


def usage(pid):
    if not pid:
        return None, None
    try:
        proc = psutil.Process(pid)
        stamp = time.monotonic()
        with proc.oneshot():
            key = (pid, proc.create_time())
            ticks = proc.cpu_times()
            total = ticks.user + ticks.system
            rss = proc.memory_info().rss / MIB
        with _sample_lock:
            previous = _samples.get(key)
            if len(_samples) > 1024:
                _samples.clear()
            if not previous or stamp - previous[0] > 0.25:
                percent = None if not previous else round(max(0, (total - previous[1]) / (stamp - previous[0]) * 100), 1)
                _samples[key] = (stamp, total, percent)
            return _samples[key][2], round(rss, 1)
    except psutil.Error:
        return None, None


def view(env):
    status, pid = state(env)
    cpu, rss = usage(pid)
    visible = {k: v for k, v in env.items() if k not in {"ready", "snapshot_cache"}}
    return dict(visible, status=status, cpu_percent=cpu, rss_mb=rss, disk_used_gb=round(disk_bytes(env) / GIB, 3))


def get_environment(env_id: str):
    with LOCK:
        return view(record(env_id))


def budgets(current_id=None):
    memory = psutil.virtual_memory()
    host_cpu = psutil.cpu_count() or 1
    active_cpu = active_mem = reserved_disk = uncommitted_mem = 0
    for env in records():
        if env["id"] == current_id:
            continue
        reserved_disk += max(0, env["disk_gb"] * GIB - disk_bytes(env))
        status, pid = state(env)
        if status != "stopped":
            active_cpu += env["cpu"]
            active_mem += env["memory_mb"]
            resident = 0
            if pid:
                try:
                    resident = psutil.Process(pid).memory_info().rss // MIB
                except psutil.Error:
                    pass
            uncommitted_mem += max(0, env["memory_mb"] - resident)
    return dict(
        max_cpu=max(0, max(1, host_cpu - max(1, host_cpu // 4)) - active_cpu),
        max_memory_mb=max(0, min(memory.available // MIB - uncommitted_mem - 1024,
                                 int(memory.total * 0.8 / MIB) - active_mem)),
        max_disk_gb=max(0, (shutil.disk_usage(data_dir()).free - reserved_disk) // GIB - 5),
    )


@lru_cache(maxsize=4)
def _engine_checks(epoch):
    rows = []
    for driver in DRIVERS.values():
        available = SUPPORTED and driver.installed()
        detail = "Installed on this host." if available else driver.instructions
        if available and driver.key == "qemu" and driver.bundled():
            detail = "Included with OmniOS. Windows Hypervisor Platform accelerates guests when available."
        if available and driver.key == "virtualbox":
            try:
                driver.cli("list", "systemproperties", timeout=8)
            except HTTPException:
                available = False
                detail = "VirtualBox is installed but its local service is inaccessible. Run OmniOS under your signed-in desktop account and check the host drivers."
        if not SUPPORTED:
            detail = "This release supports x86-64 Linux guests on Windows and Linux x86-64 hosts."
        rows.append(dict(id=driver.key, available=available, detail=detail))
    return rows


@router.get("/host")
def host():
    memory = psutil.virtual_memory()
    disk = shutil.disk_usage(data_dir())
    with LOCK:
        limits = budgets()
    return dict(hostname=socket.gethostname(), platform=platform.system(), architecture=platform.machine(),
                cpu_count=psutil.cpu_count() or 1, cpu_percent=psutil.cpu_percent(interval=0.1),
                memory_total_gb=round(memory.total / GIB, 2), memory_available_gb=round(memory.available / GIB, 2),
                memory_percent=memory.percent, disk_total_gb=round(disk.total / GIB, 2),
                disk_free_gb=round(disk.free / GIB, 2), disk_percent=round(disk.used / disk.total * 100, 1),
                engines=_engine_checks(int(time.monotonic()) // 30), limits=limits,
                recommendation=dict(cpu=min(2, limits["max_cpu"]), memory_mb=min(1024, limits["max_memory_mb"]),
                                    disk_gb=min(12, limits["max_disk_gb"])))


def validate_budget(env, start=False):
    limits = budgets(env["id"] if start else None)
    for field, limit in [("cpu", "max_cpu"), ("memory_mb", "max_memory_mb"), ("disk_gb", "max_disk_gb")]:
        requested = env[field]
        if start and field == "disk_gb":
            requested = max(0, requested - disk_bytes(env) // GIB)
        if requested > limits[limit]:
            raise HTTPException(422, f"Available {field} budget is {limits[limit]}. Reduce the allocation or free host resources.")


def free_port():
    used = {env["ssh_port"] for env in records()}
    for _ in range(32):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            if port not in used:
                return port
    raise HTTPException(503, "Cannot reserve a distinct local SSH port.")


@router.get("/environments")
def environments():
    with LOCK:
        return [view(env) for env in records()]


@router.get("/environments/{env_id}")
def environment(env_id: str):
    return get_environment(env_id)


@router.post("/environments", status_code=201)
def create(body: EnvironmentSpec):
    with mutation():
        adapter = DRIVERS[body.engine]
        if not SUPPORTED or not adapter.installed():
            raise HTTPException(503, adapter.instructions if SUPPORTED else "An x86-64 Windows or Linux host is required.")
        if any(env["name"].casefold() == body.name.strip().casefold() for env in records()):
            raise HTTPException(409, "An environment with this name already exists.")
        image = vm_images.read_image(body.image_id)
        env = dict(**body.model_dump(exclude={"name"}), name=body.name.strip(), os=image["name"],
                   id=uuid.uuid4().hex, created_at=now(), ssh_port=free_port(), installer_attached=True,
                   snapshot_cache=[], ready=False)
        validate_budget(env)
        directory = vm_dir(env["id"])
        directory.mkdir(mode=0o700)
        save_json(directory / "environment.json", env)
        try:
            adapter.create(env)
            env["ready"] = True
            save_json(directory / "environment.json", env)
        except Exception:
            try:
                adapter.remove(env)
                shutil.rmtree(directory)
            except (HTTPException, OSError):
                log.exception("Incomplete environment retained for cleanup: %s", env["id"])
            raise
        return view(env)


def require_state(env, required):
    status = state(env)[0]
    if status != required:
        raise HTTPException(409, f"This operation needs a {required} environment. Current state is {status}.")


def boot(env):
    require_state(env, "stopped")
    validate_budget(env, start=True)
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", env["ssh_port"]))
        except OSError as exc:
            raise HTTPException(409, "The assigned SSH forwarding port is busy. Close the conflicting process and retry.") from exc
    DRIVERS[env["engine"]].start(env)
    log.info("Started VM %s", env["id"])


@router.post("/environments/{env_id}/start")
def start(env_id: str):
    with mutation():
        env = record(env_id)
        boot(env)
        return view(env)


def shutdown(env):
    require_state(env, "running")
    DRIVERS[env["engine"]].stop(env)
    for _ in range(30):
        if state(env)[0] == "stopped":
            return
        time.sleep(0.4)
    raise HTTPException(409, "Power button sent. The guest is still running. Finish shutting down in its console, then refresh.")


@router.post("/environments/{env_id}/stop")
def stop(env_id: str):
    with mutation():
        env = record(env_id)
        shutdown(env)
        return view(env)


@router.post("/environments/{env_id}/restart")
def restart(env_id: str):
    with mutation():
        env = record(env_id)
        shutdown(env)
        boot(env)
        return view(env)


@router.post("/environments/{env_id}/console")
def console(env_id: str):
    with LOCK:
        env = record(env_id)
        require_state(env, "running")
        DRIVERS[env["engine"]].console(env)
        return view(env)


@router.post("/environments/{env_id}/installer")
def installer(env_id: str, body: Installer):
    with mutation():
        env = record(env_id)
        require_state(env, "stopped")
        DRIVERS[env["engine"]].installer(env, body.attached)
        env["installer_attached"] = body.attached
        save_json(vm_dir(env_id) / "environment.json", env)
        return view(env)


@router.delete("/environments/{env_id}")
def delete(env_id: str):
    with mutation():
        env = record(env_id)
        if env.get("ready", True):
            require_state(env, "stopped")
        if not DRIVERS[env["engine"]].installed():
            raise HTTPException(503, DRIVERS[env["engine"]].instructions)
        DRIVERS[env["engine"]].remove(env)
        env["ready"] = False
        save_json(vm_dir(env_id) / "environment.json", env)
        shutil.rmtree(vm_dir(env_id))
        return {"deleted": env_id}


def snapshot_tag(name, attached):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    encoded = base64.urlsafe_b64encode(name.encode()).decode().rstrip("=")
    return f"omnios.{stamp}.{uuid.uuid4().hex}.{int(attached)}.{encoded}"


def parse_snapshot(tag, env_id):
    match = re.fullmatch(r"omnios\.(\d{14})\.([a-f0-9]{32})\.([01])\.([A-Za-z0-9_-]+)", tag)
    if match:
        stamp, uid, attached, name = match.groups()
        try:
            label = base64.urlsafe_b64decode(name + "=" * (-len(name) % 4)).decode()
            created = datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
            return dict(id=uid, name=label, env_id=env_id, created_at=created.isoformat(), installer_attached=attached == "1")
        except (ValueError, UnicodeError):
            pass
    return None


def snapshot_pairs(env, cached=False):
    tags = env["snapshot_cache"] if cached else DRIVERS[env["engine"]].snapshots(env)
    return [(tag, item) for tag in tags if (item := parse_snapshot(tag, env["id"]))]


def cache_snapshots(env):
    env["snapshot_cache"] = [tag for tag, _ in snapshot_pairs(env)]
    save_json(vm_dir(env["id"]) / "environment.json", env)


@router.get("/snapshots")
def snapshots():
    with LOCK:
        items = [item for env in records() for _, item in snapshot_pairs(env, cached=state(env)[0] != "stopped")]
        return sorted(items, key=lambda item: item["created_at"], reverse=True)


@router.post("/environments/{env_id}/snapshots", status_code=201)
def snapshot_create(env_id: str, body: SnapshotSpec):
    with mutation():
        env = record(env_id)
        require_state(env, "stopped")
        tag = snapshot_tag(body.name.strip(), env["installer_attached"])
        DRIVERS[env["engine"]].snapshot(env, "create", tag)
        cache_snapshots(env)
        return parse_snapshot(tag, env_id)


def change_snapshot(env_id, snapshot_id, action):
    with mutation():
        env = record(env_id)
        require_state(env, "stopped")
        for tag, item in snapshot_pairs(env):
            if item["id"] == snapshot_id:
                DRIVERS[env["engine"]].snapshot(env, action, tag)
                if action == "restore" and env["engine"] == "virtualbox":
                    env["installer_attached"] = item["installer_attached"]
                cache_snapshots(env)
                return item
        raise HTTPException(404, "Snapshot not found for this environment.")


@router.post("/environments/{env_id}/snapshots/{snapshot_id}/restore")
def snapshot_restore(env_id: str, snapshot_id: str):
    return change_snapshot(env_id, snapshot_id, "restore")


@router.delete("/environments/{env_id}/snapshots/{snapshot_id}")
def snapshot_delete(env_id: str, snapshot_id: str):
    return change_snapshot(env_id, snapshot_id, "delete")
