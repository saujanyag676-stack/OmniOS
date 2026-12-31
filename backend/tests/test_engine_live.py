"""Opt-in native storage integration using a real publisher-verified Linux ISO."""
import os

import pytest

from omnios import engine, vm_images


@pytest.mark.skipif(not os.environ.get("OMNIOS_LIVE_DRIVER"), reason="Requires a native engine and verified installer ISO")
def test_native_snapshot_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNIOS_DATA_DIR", str(tmp_path / "isolated-library"))
    limits = engine.budgets()
    if limits["max_memory_mb"] < 256 or limits["max_cpu"] < 1 or limits["max_disk_gb"] < 1:
        pytest.skip("Insufficient host resource budget for a disposable VM")
    image = vm_images.import_image(vm_images.ImportImage(path=os.environ["OMNIOS_LIVE_ISO"],
                                                          sha256=os.environ["OMNIOS_LIVE_SHA256"]))
    env = engine.create(engine.EnvironmentSpec(name="OmniOS integration", image_id=image["id"],
                        engine=os.environ["OMNIOS_LIVE_DRIVER"], cpu=1, memory_mb=256, disk_gb=1))
    try:
        assert env["status"] == "stopped"
        assert engine.snapshots() == []
        snap = engine.snapshot_create(env["id"], engine.SnapshotSpec(name="Baseline"))
        assert [item["id"] for item in engine.snapshots()] == [snap["id"]]
        engine.snapshot_restore(env["id"], snap["id"])
        engine.snapshot_delete(env["id"], snap["id"])
        assert engine.snapshots() == []
        assert not engine.installer(env["id"], engine.Installer(attached=False))["installer_attached"]
    finally:
        engine.delete(env["id"])
    assert engine.environments() == []
