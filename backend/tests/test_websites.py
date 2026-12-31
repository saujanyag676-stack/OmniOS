import io
import json
import secrets
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from omnios import github_actions, websites
from omnios.main import create_app
from omnios.webcheck import Check, Evidence, Probe

RUN_ID = "abc123" + "0" * 26
PNG = b"\x89PNG\r\n\x1a\n"


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNIOS_DATA_DIR", str(tmp_path))
    token = secrets.token_hex(32)
    with TestClient(create_app(token), base_url="http://127.0.0.1",
                    headers={"Authorization": "Bearer " + token}) as client:
        yield client


@pytest.mark.parametrize("url", ["http://localhost:3000/", "https://127.0.0.1/", "https://[::1]/",
                                "https://example.com/?token=secret", "https://example.org/#key",
                                "file:///tmp/index.html", "https://user:pass@example.org/"])
def test_remote_rejects_private_page_inputs(api, url):
    result = api.post("/api/web/runs", json={"check": {"url": url}, "targets": ["macos"], "public_consent": True})
    assert result.status_code == 422


def test_localhost_and_public_consent(api):
    assert Probe(url="http://localhost:3000", run_id=RUN_ID, target="windows").url.endswith("3000")
    assert api.post("/api/web/runs", json={"check": {"url": "https://example.org"}, "targets": ["ubuntu"]}).status_code == 422
    assert api.post("/api/web/runs", json={"check": {"url": "https://example.org"}, "targets": ["macos", "macos"],
                                          "public_consent": True}).status_code == 422


def test_import_reports_only_for_matching_target_and_run():
    evidence = Evidence(run_id=RUN_ID, target="macos", browser="WebKit", os_version="26", status="passed",
                        http_status=200, screenshot=True)
    archive = io.BytesIO()
    with ZipFile(archive, "w") as files:
        files.writestr("result.json", evidence.model_dump_json())
        files.writestr("screen.png", PNG)
    raw = archive.getvalue()
    assert github_actions.read_archive(raw, RUN_ID, "macos") == (evidence, PNG)
    with pytest.raises(ValueError, match="does not match"):
        github_actions.read_archive(raw, RUN_ID, "ubuntu")
    with pytest.raises(ValueError, match="does not match"):
        github_actions.read_archive(raw, "0" * 32, "macos")
    with ZipFile(archive, "a") as files:
        files.writestr("../escape", b"bad")
    with pytest.raises(ValueError, match="Unexpected"):
        github_actions.read_archive(archive.getvalue(), RUN_ID, "macos")


def test_public_dispatch_is_explicit_and_correlated(monkeypatch):
    requests = []

    def call(endpoint, body=None):
        requests.append((endpoint, body))
        if body:
            return b'{"workflow_run_id":123}'
        return b'{"visibility":"public","default_branch":"main"}'

    monkeypatch.setattr(github_actions, "call", call)
    run = {"id": RUN_ID, "check": Check(url="https://example.org/").model_dump(), "targets": ["windows", "ubuntu"]}
    assert github_actions.dispatch("owner/project", run) == 123
    assert requests[1][1]["inputs"]["platforms"] == "ubuntu"
    assert requests[1][1]["inputs"]["run_id"] == RUN_ID
    monkeypatch.setattr(github_actions, "call", lambda endpoint: b'{"visibility":"private"}')
    with pytest.raises(ValueError, match="public"):
        github_actions.dispatch("owner/project", run)


def test_combined_results_and_export(api, monkeypatch):
    monkeypatch.setattr(github_actions, "cli", lambda: "gh")
    monkeypatch.setattr(github_actions, "dispatch", lambda repo, run: 789)
    monkeypatch.setattr(github_actions, "progress",
                        lambda repo, wid: (True, {}, {f"omnios-{RUN_ID}-ubuntu": {"id": 1}}))
    monkeypatch.setattr(github_actions, "artifact", lambda repo, item, run_id, target: (
        Evidence(run_id=run_id, target=target, browser="Chrome", os_version="24.04",
                 status="passed", screenshot=True, http_status=200), PNG))
    monkeypatch.setattr(websites.uuid, "uuid4", lambda: type("Id", (), {"hex": RUN_ID})())
    monkeypatch.setattr(websites.pool, "submit", lambda task, run, resume: task(run, resume))
    request = {"check": {"url": "https://example.org/"}, "targets": ["ubuntu", "macos"], "public_consent": True}
    assert api.post("/api/web/runs", json=request).status_code == 202
    url = "/api/web/runs/" + RUN_ID
    result = api.get(url).json()
    assert result["workflow_id"] == 789 and result["status"] == "failed"
    assert [r["status"] for r in result["results"]] == ["passed", "failed"]
    assert api.get(url + "/ubuntu/screen").content == PNG
    assert api.get(url + "/macos/screen").status_code == 404
    with ZipFile(io.BytesIO(api.get(url + "/report").content)) as report:
        assert set(report.namelist()) == {"report.json", "ubuntu.png"}
        assert json.loads(report.read("report.json")) == result
