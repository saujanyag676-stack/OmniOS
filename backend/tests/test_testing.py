import json
import socket
import sqlite3
import tarfile
import threading
import time
from pathlib import Path

import paramiko
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from omnios import guest, testing


def make_target(key, ident="linux-a"):
    return {"environment_id": ident, "username": "runner", "key_path": str(key),
            "host_fingerprint": "SHA256:" + "A" * 43}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNIOS_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project"
    project.mkdir()
    (project / "test_math.py").write_text("def test_sum(): assert 1 + 1 == 2\n")
    key = tmp_path / "private-key"
    key.write_text("test fixture")
    monkeypatch.setattr(testing, "_environment", lambda ident: {
        "id": ident, "name": ident, "os": "Linux", "status": "running", "ssh_port": 55555})
    app = FastAPI()
    app.include_router(testing.router)
    return TestClient(app), {"source_type": "local", "source": str(project), "preset": "python",
                             "targets": [make_target(key)]}


def test_comparison_and_report(workspace, monkeypatch):
    client, request = workspace
    request["targets"].append(make_target(request["targets"][0]["key_path"], "linux-b"))
    def execute(req, target, env, archive, progress, revision):
        with tarfile.open(archive) as tar:
            assert tar.getnames() == ["test_math.py"]
        progress("collecting tests")
        return (guest.CommandResult(0, "1 passed") if env["id"] == "linux-a"
                else guest.CommandResult(1, "FAILED test_math.py::test_sum - AssertionError"))
    monkeypatch.setattr(testing, "run_in_guest", execute)
    created = client.post("/runs", json=request)
    assert created.status_code == 202
    ident = created.json()["id"]
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        run = client.get(f"/runs/{ident}").json()
        if run["status"] == "failed":
            break
        time.sleep(0.05)
    assert [t["status"] for t in run["results"]] == ["passed", "failed"]
    assert run["results"][1]["failures"] == ["test_math.py::test_sum - AssertionError"]
    assert client.get("/runs").json()[0]["id"] == ident
    report = client.get(f"/runs/{ident}/report")
    assert report.status_code == 200
    assert "linux-b" in report.text and "FAILED test_math" in report.text
    assert request["targets"][0]["key_path"] not in json.dumps(run)


def test_single_owner_orphan_recovery(workspace):
    run = {"id": "sample", "created_at": "2026-01-01", "status": "running",
           "results": [{"name": "test", "status": "running"}]}
    testing._save(run)
    path = testing._db_path()
    testing._initialized.discard(path)
    assert testing.get_run("sample")["status"] == "running"
    with sqlite3.connect(path) as db:
        db.execute("UPDATE workers SET started = -1")
    testing._initialized.discard(path)
    assert testing.get_run("sample")["results"][0]["status"] == "interrupted"


def test_stopped_guest_and_invalid_sources(workspace, monkeypatch):
    client, req = workspace
    monkeypatch.setattr(testing, "_environment", lambda _: {"name": "Dev", "status": "stopped"})
    assert client.post("/runs", json=req).status_code == 409
    for url in ["file:///tmp/test", "https://token@example.org/org/repo", "https://host/repo?secret=1"]:
        assert client.post("/runs", json={**req, "source_type": "git", "source": url}).status_code == 422
    assert client.post("/runs", json={**req, "preset": "cli", "arguments": ["../outside"]}).status_code == 422
    assert client.post("/runs", json={**req, "targets": req["targets"] * 2}).status_code == 422


def test_archiving_omits_keys_dependencies_and_links(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    key = project / "custom_credential"
    public = key.with_suffix(".pub")
    for name in [".env.prod", "hello world.py", "client.pem", key.name, public.name]:
        (project / name).write_text(name)
    (project / ".git").mkdir()
    (project / ".git" / "config").write_text("token")
    for directory in (".omnios-dev", ".omnios-live-vbox"):
        (project / directory).mkdir()
        (project / directory / "testing.sqlite3").write_text("private run history")
    output = tmp_path / "archive.tar.gz"
    guest.build_archive(project, output, {public})
    with tarfile.open(output) as tar:
        assert tar.getnames() == ["hello world.py"]


def test_real_ssh_rejects_unknown_guest_before_authentication(tmp_path):
    """An actual loopback SSH handshake, stopped before authentication or any command."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    private = Ed25519PrivateKey.generate()
    key_path = tmp_path / "test_ed25519"
    key_path.write_bytes(private.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.OpenSSH, serialization.NoEncryption()))
    host_key = paramiko.Ed25519Key.from_private_key_file(str(key_path))
    authenticated = threading.Event()
    class RefusingServer(paramiko.ServerInterface):
        def check_auth_publickey(self, *args):
            authenticated.set()
            return paramiko.AUTH_FAILED

    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(5)
        def serve():
            conn, _ = server.accept()
            with conn, paramiko.Transport(conn) as transport:
                transport.add_server_key(host_key)
                try:
                    transport.start_server(server=RefusingServer())
                    transport.accept(2)
                except (ConnectionError, EOFError):
                    pass  # Rejecting the server key closes this connection immediately.
        thread = threading.Thread(target=serve)
        thread.start()
        request = guest.RunRequest(source_type="git", source="https://example.org/example.git",
                                   preset="node", targets=[make_target(key_path)])
        try:
            with pytest.raises(ValueError, match="identity mismatch"):
                guest.run_in_guest(request, request.targets[0], {"status":"running", "ssh_port":server.getsockname()[1]},
                                   None, lambda _: None)
        finally:
            thread.join(timeout=6)
    assert not thread.is_alive() and not authenticated.is_set()


def test_cli_and_script_arguments_stay_literal(tmp_path):
    request = guest.RunRequest(source_type="local", source=str(tmp_path), preset="script",
                               arguments=["testing/my script.sh", "a;echo unsafe", "$(hostname)"],
                               targets=[make_target(tmp_path / "key")])
    assert guest._command(request) == ["sh", "./testing/my script.sh", "a;echo unsafe", "$(hostname)"]
