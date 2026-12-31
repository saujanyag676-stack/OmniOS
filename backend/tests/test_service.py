import secrets
import time

import pytest
from fastapi.testclient import TestClient

from omnios.main import create_app


@pytest.fixture()
def service(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNIOS_DATA_DIR", str(tmp_path))
    token = secrets.token_hex(32)
    with TestClient(create_app(token), base_url="http://127.0.0.1") as client:
        yield client, {"Authorization": "Bearer " + token}


def test_private_session(service):
    client, headers = service
    assert client.get("/api/health").status_code == 401
    assert client.get("/api/health", headers=headers).json()["status"] == "online"
    assert client.get("/api/health", headers={**headers, "Host": "outside.example"}).status_code == 403
    assert client.get("/api/health", headers=headers).headers["cache-control"] == "no-store"


def test_real_telemetry_and_routes(service):
    client, headers = service
    time.sleep(1.1)
    sample = client.get("/api/telemetry", headers=headers).json()["samples"][-1]
    assert 0 <= sample["cpu"] <= 100
    assert 0 < sample["memory"] <= 100
    schema = client.get("/api/openapi.json", headers=headers).json()
    assert schema["security"] == [{"workspaceSession": []}]
    paths = schema["paths"]
    for path in ("/api/environments", "/api/runs", "/api/snapshots", "/api/assistant/analyze"):
        assert path in paths
    assert client.get("/api/environments", headers=headers).json() == []


def test_rejects_weak_session_token():
    with pytest.raises(ValueError):
        create_app("default")
