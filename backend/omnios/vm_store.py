"""Private on-disk state shared by the API and detached QEMU controllers."""
import json
import os
import re
import sys
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

LOCK = threading.RLock()


def bundled_path(name: str) -> Path | None:
    """Installer files live beside the service, including for detached workers."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return None
    return Path(sys.executable).parent / name


def now():
    return datetime.now(timezone.utc).isoformat()


def data_dir():
    default = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "OmniOS"
    path = Path(os.environ.get("OMNIOS_DATA_DIR", default)).resolve()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def bucket(name):
    directory = data_dir() / name
    directory.mkdir(mode=0o700, exist_ok=True)
    return directory


def vm_dir(env_id):
    if not re.fullmatch(r"[a-f0-9]{32}", env_id):
        raise HTTPException(404, "Environment not found.")
    return bucket("vms") / env_id


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, value):
    temp = path.with_name(f".{uuid.uuid4().hex}.tmp")
    try:
        with temp.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def records():
    return [read_json(p) for p in sorted(bucket("vms").glob("*/environment.json"))]


def record(env_id):
    path = vm_dir(env_id) / "environment.json"
    if not path.exists():
        raise HTTPException(404, "Environment not found.")
    return read_json(path)


@contextmanager
def file_lock(path, busy_message, *, wait=False):
    """Hold a nonblocking lock across desktop processes until the operation ends."""
    with path.open("a+b") as fp:
        if os.name == "nt":
            import msvcrt
            if fp.tell() == 0:
                fp.write(b"0")
                fp.flush()
            fp.seek(0)
            try:
                msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise HTTPException(409, busy_message) from exc
        else:
            import fcntl
            try:
                fcntl.flock(fp.fileno(), fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise HTTPException(409, busy_message) from exc
        try:
            yield
        finally:
            if os.name == "nt":
                fp.seek(0)
                msvcrt.locking(fp.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fp.fileno(), fcntl.LOCK_UN)


@contextmanager
def mutation():
    """Serialize disk and resource changes across desktop instances."""
    with LOCK, file_lock(data_dir() / ".vm.lock", "Another OmniOS instance is changing the VM library. Retry shortly.",
                         wait=True):
        yield
