"""End-to-end tests against an explicitly supplied, disposable Linux SSH guest."""

import json
import os
import secrets
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from omnios import testing


@pytest.mark.skipif(not os.getenv("OMNIOS_TEST_GUEST_PORT"), reason="A provisioned Linux SSH guest is required.")
@pytest.mark.parametrize("preset,expected", [("python", "1 passed"), ("node", "arithmetic"),
                                            ("cli", "a;literal"), ("script", "expected failure")])
def test_project_in_real_linux_guest(tmp_path, monkeypatch, preset, expected):
    project = tmp_path / "example"
    project.mkdir()
    (project / "test_example.py").write_text("def test_answer(): assert 6 * 7 == 42\n")
    (project / "package.json").write_text(json.dumps({"name":"example", "version":"1.0.0", "private":True,
                                                      "scripts":{"test":"node --test example.test.cjs"}}))
    (project / "example.test.cjs").write_text(
        "const test = require('node:test'); const assert = require('node:assert/strict');\n"
        "test('arithmetic', () => assert.equal(6 * 7, 42));\n")
    cli = project / "show-argument"
    cli.write_bytes(b"#!/bin/sh\nprintf '%s\\n' \"$1\"\n")
    cli.chmod(0o755)
    (project / "fail.sh").write_bytes(b"echo 'expected failure' >&2\nexit 17\n")
    args = {"cli":["show-argument", "a;literal"], "script":["fail.sh"]}.get(preset, [])
    port = int(os.environ["OMNIOS_TEST_GUEST_PORT"])
    environment = os.environ.get("OMNIOS_TEST_ENVIRONMENT_ID")
    if environment:
        from omnios.main import create_app
        token = secrets.token_urlsafe(32)
        client = TestClient(create_app(token), headers={"Authorization":"Bearer " + token})
        endpoint = "/api/runs"
    else:
        # Container fixtures supply the forwarded port directly. Transport and execution are real.
        monkeypatch.setenv("OMNIOS_DATA_DIR", str(tmp_path / "state"))
        monkeypatch.setattr(testing, "_environment", lambda ident: {
            "id":ident, "name":"Linux guest", "status":"running","os":"Linux","ssh_port":port})
        app = FastAPI()
        app.include_router(testing.router)
        client = TestClient(app)
        environment = "guest"
        endpoint = "/runs"
    response = client.post(endpoint, json={"source_type":"local","source":str(project),"preset":preset,
        "targets":[{"environment_id":environment,"username":os.environ["OMNIOS_TEST_GUEST_USER"],
                    "key_path":os.environ["OMNIOS_TEST_GUEST_KEY"],
                    "host_fingerprint":os.environ["OMNIOS_TEST_GUEST_FINGERPRINT"]}],
        "arguments":args, "timeout_seconds":45})
    assert response.status_code == 202, response.text
    ident = response.json()["id"]
    deadline = time.monotonic() + 110
    while time.monotonic() < deadline:
        run = client.get(endpoint + "/" + ident).json()
        if run["status"] not in ("queued", "running"):
            break
        time.sleep(0.2)
    result = run["results"][0]
    assert result["status"] == ("failed" if preset == "script" else "passed"), result
    assert result["exit_code"] == (17 if preset == "script" else 0)
    assert expected in result["log"] and result["duration_seconds"] > 0
    assert expected in client.get(f"{endpoint}/{ident}/report").text
