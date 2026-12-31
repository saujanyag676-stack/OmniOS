"""Import verified Linux installers into an immutable, content-addressed library."""
import hashlib
import os
import shutil
import stat
import threading
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .vm_store import bucket, bundled_path, mutation, read_json, save_json

router = APIRouter()
CATALOG = [{
    "id": "alpine-virt-3.23.8",
    "name": "Alpine Linux 3.23.8 · Virtual x86_64",
    "url": "https://dl-cdn.alpinelinux.org/alpine/v3.23/releases/x86_64/alpine-virt-3.23.8-x86_64.iso",
    "sha256": "5e0879304cfbc433bcafd007f5ef88f6c717020bf739a7636b5d5598fd1b4671",
}]
MAX_SIZE = 16 * 1024 ** 3
RESERVE = 5 * 1024 ** 3
jobs = {}
job_lock = threading.Lock()


class ImportImage(BaseModel):
    path: str = Field(min_length=1, max_length=4096)
    sha256: str = Field(pattern=r"^[A-Fa-f0-9]{64}$")
    name: str | None = Field(default=None, min_length=1, max_length=100)


class DownloadImage(BaseModel):
    catalog_id: str


def read_image(image_id):
    import re
    if not re.fullmatch(r"[a-f0-9]{64}", image_id):
        raise HTTPException(404, "Installer not found.")
    image = bucket("images") / f"{image_id}.json"
    if not image.exists() or not image.with_suffix(".iso").is_file():
        raise HTTPException(404, "Installer not found. Import or download the ISO again.")
    return read_json(image)


def install(chunks, expected, name, on_bytes=None):
    library = bucket("images")
    limit = min(MAX_SIZE, shutil.disk_usage(library).free - RESERVE)
    digest = hashlib.sha256()
    size = 0
    temp = library / f".{uuid.uuid4().hex}.part"
    try:
        with temp.open("xb") as stream:
            for chunk in chunks:
                size += len(chunk)
                if size > limit:
                    raise HTTPException(422, "Installer exceeds the 16 GiB limit or the available disk budget.")
                stream.write(chunk)
                digest.update(chunk)
                if on_bytes:
                    on_bytes(size)
        if digest.hexdigest() != expected:
            raise HTTPException(422, "SHA-256 mismatch. Check the official publisher checksum.")
        with temp.open("rb") as stream:
            stream.seek(16 * 2048 + 1)
            if stream.read(5) != b"CD001":
                raise HTTPException(422, "This file is not an ISO 9660 installer.")
        item = dict(id=expected, name=name, sha256=expected, size_bytes=size)
        with mutation():
            target = library / f"{expected}.iso"
            if target.exists() and target.with_suffix(".json").exists():
                return read_image(expected)
            os.replace(temp, target)
            save_json(target.with_suffix(".json"), item)
        return item
    finally:
        temp.unlink(missing_ok=True)


@router.get("/images")
def images():
    return [read_image(path.stem) for path in bucket("images").glob("*.json")]


def local_installer(item):
    path = bundled_path("media/" + item["url"].rsplit("/", 1)[-1])
    return path if path and path.is_file() else None


@router.get("/images/catalog")
def catalog():
    return [dict(item, bundled=local_installer(item) is not None) for item in CATALOG]


@router.post("/images/bundled", status_code=201)
def import_bundled(body: DownloadImage):
    item = next((row for row in CATALOG if row["id"] == body.catalog_id), None)
    path = local_installer(item) if item else None
    if not path:
        raise HTTPException(404, "Included image is unavailable. Download it from the official catalog.")
    return import_image(ImportImage(path=str(path), sha256=item["sha256"], name=item["name"]))


@router.post("/images/import", status_code=201)
def import_image(body: ImportImage):
    path = Path(body.path)
    if not path.is_absolute() or path.suffix.lower() != ".iso" or body.path.startswith(("\\\\", "//")):
        raise HTTPException(422, "Choose an absolute local path to a Linux .iso installer.")
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SIZE:
            raise HTTPException(422, "Choose a regular installer ISO up to 16 GiB.")
        with path.open("rb") as stream:
            return install(iter(lambda: stream.read(1024 ** 2), b""), body.sha256.lower(), body.name or path.stem)
    except OSError as exc:
        raise HTTPException(422, "Unable to read the ISO or write to the image library. Check the path and free space.") from exc


def download_job(job_id, item):
    def update(**values):
        with job_lock:
            jobs[job_id].update(values)
    try:
        update(status="downloading")
        with httpx.stream("GET", item["url"], timeout=30, follow_redirects=False) as response:
            response.raise_for_status()
            size = int(response.headers.get("content-length", 0))
            def report(count):
                if size:
                    update(progress=min(99, int(count * 100 / size)))
            install(response.iter_bytes(256 * 1024), item["sha256"], item["name"], report)
        update(status="complete", progress=100)
    except (httpx.HTTPError, HTTPException, OSError, ValueError) as exc:
        message = exc.detail if isinstance(exc, HTTPException) else "Download failed. Check network access and free disk space, then retry."
        update(status="failed", error=message)


@router.post("/images/download", status_code=202)
def download(body: DownloadImage):
    item = next((row for row in CATALOG if row["id"] == body.catalog_id), None)
    if not item:
        raise HTTPException(404, "Unknown official installer.")
    with job_lock:
        for job in jobs.values():
            if job["catalog_id"] == item["id"] and job["status"] in ("queued", "downloading"):
                return job.copy()
        job_id = uuid.uuid4().hex
        # Completed entries are bounded, while callers can always list installed ISOs.
        if len(jobs) >= 64:
            jobs.pop(next(iter(jobs)))
        job = dict(id=job_id, catalog_id=item["id"], status="queued", progress=0, error=None)
        jobs[job_id] = job
        if (bucket("images") / f"{item['sha256']}.json").exists():
            read_image(item["sha256"])
            job.update(status="complete", progress=100)
        else:
            threading.Thread(target=download_job, args=(job_id, item), daemon=True).start()
        return job.copy()


@router.get("/images/download/{job_id}")
def download_progress(job_id: str):
    with job_lock:
        if job_id not in jobs:
            raise HTTPException(404, "Download session ended. Check the image library or retry.")
        return jobs[job_id].copy()
