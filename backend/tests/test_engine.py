import hashlib
import os
import uuid

import pytest
from fastapi import HTTPException

from omnios import engine, vm_drivers, vm_images
from omnios.vm_drivers import Qemu
from omnios.vm_store import record, save_json, vm_dir


@pytest.fixture(autouse=True)
def private_library(monkeypatch, tmp_path):
    monkeypatch.setenv("OMNIOS_DATA_DIR", str(tmp_path / "omnios"))


def iso(tmp_path):
    path = tmp_path / "test.iso"
    contents = bytes(16 * 2048) + b"\x01CD001\x01" + bytes(2048)
    path.write_bytes(contents)
    return path, hashlib.sha256(contents).hexdigest()


def test_images_require_valid_digest_and_container(tmp_path):
    path, digest = iso(tmp_path)
    with pytest.raises(HTTPException, match="SHA-256 mismatch"):
        vm_images.import_image(vm_images.ImportImage(path=str(path), sha256="0" * 64))
    path.write_bytes(b"wrong format")
    wrong_digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(HTTPException, match="ISO 9660"):
        vm_images.import_image(vm_images.ImportImage(path=str(path), sha256=wrong_digest))
    assert vm_images.images() == []
    path, digest = iso(tmp_path)
    body = vm_images.ImportImage(path=str(path), sha256=digest)
    assert vm_images.import_image(body) == vm_images.import_image(body)
    assert len(vm_images.images()) == 1


def test_unsafe_ids_never_escape_library():
    with pytest.raises(HTTPException):
        engine.get_environment("../images")


def test_packaged_qemu_pair_and_override(monkeypatch, tmp_path):
    packaged = tmp_path / "OmniOS" / "qemu"
    override = tmp_path / "external"
    monkeypatch.setattr(vm_drivers, "bundled_path", lambda name: packaged)
    monkeypatch.setenv("OMNIOS_QEMU_DIR", str(override))
    suffix = ".exe" if os.name == "nt" else ""
    for directory in (packaged, override):
        directory.mkdir(parents=True)
        (directory / ("qemu-system-x86_64" + suffix)).touch()
    (packaged / ("qemu-img" + suffix)).touch()
    assert Qemu().bundled()
    assert vm_drivers.executable("qemu-system-x86_64") == str(packaged / ("qemu-system-x86_64" + suffix))
    (override / ("qemu-img" + suffix)).touch()
    assert not Qemu().bundled()
    assert vm_drivers.executable("qemu-img") == str(override / ("qemu-img" + suffix))


def test_bundled_installer_requires_pinned_checksum(tmp_path, monkeypatch):
    path, digest = iso(tmp_path)
    monkeypatch.setattr(vm_images, "bundled_path", lambda name: path)
    item = {**vm_images.CATALOG[0], "sha256": digest}
    monkeypatch.setattr(vm_images, "CATALOG", [item])
    request = vm_images.DownloadImage(catalog_id=item["id"])
    assert vm_images.catalog()[0]["bundled"]
    path.write_bytes(b"tampered")
    with pytest.raises(HTTPException, match="SHA-256 mismatch"):
        vm_images.import_bundled(request)
    assert vm_images.images() == []
    iso(tmp_path)
    assert vm_images.import_bundled(request)["id"] == digest
    path.unlink()
    assert not vm_images.catalog()[0]["bundled"]
    assert vm_images.read_image(digest)["id"] == digest


def test_disk_commitments_include_stopped_environments(monkeypatch):
    env_id = uuid.uuid4().hex
    vm_dir(env_id).mkdir()
    available = engine.budgets()["max_disk_gb"]
    save_json(vm_dir(env_id) / "environment.json",
              dict(id=env_id, cpu=2, memory_mb=1024, disk_gb=7, engine="qemu"))
    monkeypatch.setattr(engine, "state", lambda env: ("stopped", None))
    assert engine.budgets()["max_disk_gb"] <= available - 7
    assert engine.budgets(env_id)["max_disk_gb"] >= available - 1


def test_qemu_start_arguments_have_loopback_and_private_monitor(monkeypatch):
    monkeypatch.setattr("omnios.vm_drivers.run", lambda *args: "whpx tcg")
    monkeypatch.setattr("omnios.vm_drivers.executable", lambda name: name)
    env = dict(id=uuid.uuid4().hex, name="Test", cpu=1, memory_mb=512, image_id="a" * 64,
               ssh_port=51444, installer_attached=True)
    args = Qemu().command(env)
    assert "user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:51444-:22" in args
    assert args[args.index("-qmp") + 1] == "stdio"
    assert "-cdrom" in args
    env["installer_attached"] = False
    assert "-cdrom" not in Qemu().command(env)


def test_snapshot_names_round_trip_and_unrelated_snapshots_are_ignored():
    tag = engine.snapshot_tag("Clean Linux (1)", True)
    assert engine.parse_snapshot(tag, "vm")["name"] == "Clean Linux (1)"
    assert engine.parse_snapshot("some other snapshot", "vm") is None


def test_running_disk_operations_rejected(monkeypatch):
    env_id = uuid.uuid4().hex
    vm_dir(env_id).mkdir()
    save_json(vm_dir(env_id) / "environment.json", dict(id=env_id, ready=True, engine="qemu", snapshot_cache=[]))
    monkeypatch.setattr(engine, "state", lambda env: ("running", 12345))
    for operation in [lambda: engine.snapshot_create(env_id, engine.SnapshotSpec(name="snapshot")),
                      lambda: engine.delete(env_id), lambda: engine.installer(env_id, engine.Installer(attached=False))]:
        with pytest.raises(HTTPException, match="needs a stopped environment"):
            operation()
    assert record(env_id)["ready"]
