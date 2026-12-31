import io
import json
import secrets
import threading
import time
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


def test_export_waits_for_all_targets_and_workflow_confirmation(api, monkeypatch):
    """A second desktop can poll the same library without stealing a live run."""
    first_poll = threading.Event()
    finish = threading.Event()
    calls = []
    monkeypatch.setattr(github_actions, "cli", lambda: "gh")
    monkeypatch.setattr(github_actions, "dispatch", lambda repo, run: calls.append(run["id"]) or 789)
    monkeypatch.setattr(websites.uuid, "uuid4", lambda: type("Id", (), {"hex": RUN_ID})())

    def results(repo, workflow):
        remote = {f"omnios-{RUN_ID}-{target}": {"id": index}
                  for index, target in enumerate(("ubuntu", "macos"))}
        if not first_poll.is_set():
            first_poll.set()
            return False, {"macos": "in_progress"}, remote
        assert finish.wait(10)
        return True, {}, remote

    def artifact(repo, item, run_id, target):
        return Evidence(run_id=run_id, target=target, browser=target, os_version="1",
                        status="passed", screenshot=True, http_status=200), PNG

    monkeypatch.setattr(github_actions, "progress", results)
    monkeypatch.setattr(github_actions, "artifact", artifact)
    monkeypatch.setattr(websites, "time", type("Clock", (), {
        "monotonic": staticmethod(time.monotonic), "sleep": staticmethod(lambda seconds: None)})())
    request = {"check": {"url": "https://example.org/"}, "targets": ["ubuntu", "macos"], "public_consent": True}
    assert api.post("/api/web/runs", json=request).status_code == 202
    url = "/api/web/runs/" + RUN_ID
    try:
        assert first_poll.wait(5)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            run = api.get(url).json()
            if all(r["status"] == "passed" for r in run["results"]):
                break
            time.sleep(0.02)
        assert all(r["status"] == "passed" for r in run["results"])
        assert run["status"] == "running" and not run["report_ready"]
        with monkeypatch.context() as second:
            second.setattr(websites, "active", set())
            assert api.get("/api/web/runs").json()[0]["status"] == "running"
            assert api.get(url).json()["status"] == "running"
        assert api.get(url + "/report").status_code == 409
    finally:
        finish.set()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if api.get(url).json()["report_ready"]:
            break
        time.sleep(0.02)
    assert calls == [RUN_ID]
    assert api.get(url).json()["status"] == "passed"
    assert api.get(url + "/report").status_code == 200
    # A stale poll must not reopen a run completed by the original worker.
    websites.schedule(run, resume=True)
    assert api.get(url).json()["status"] == "passed"


def test_export_rejects_missing_or_pending_target_even_if_summary_claims_passed(api):
    targets = ["windows", "ubuntu", "macos"]
    run = {"id": RUN_ID, "created_at": "2026-01-01T00:00:00Z", "status": "passed", "targets": targets,
           "results": [{"target": target, "status": "passed", "screenshot": False} for target in targets]}
    url = "/api/web/runs/" + RUN_ID
    for status in ("queued", "running", "missing"):
        run["results"] = [{"target": target, "status": "passed", "screenshot": False} for target in targets[:2]]
        if status != "missing":
            run["results"].append({"target": "macos", "status": status, "screenshot": False})
        with websites.database() as db:
            db.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?)",
                       (RUN_ID, run["created_at"], "passed", json.dumps(run)))
        assert not api.get(url).json()["report_ready"]
        assert api.get(url + "/report").status_code == 409


def test_resuming_dispatched_run_looks_up_original_workflow(api, monkeypatch):
    monkeypatch.setattr(websites.pool, "submit", lambda task, run, resume: task(run, resume))
    monkeypatch.setattr(github_actions, "find_run", lambda repo, run_id: 987)
    monkeypatch.setattr(github_actions, "dispatch", lambda *args: pytest.fail("Duplicate dispatch"))
    monkeypatch.setattr(github_actions, "progress", lambda repo, wid: (True, {}, {}))
    run = {"id": RUN_ID, "created_at": "2026-01-01T00:00:00Z", "status": "running",
           "targets": ["ubuntu"], "results": [{"target": "ubuntu", "status": "running", "screenshot": False}],
           "dispatched": True, "workflow_id": None, "awaiting_workflow": True, "repository": "owner/project",
           "check": {"url": "https://example.org/"}}
    websites.store(run)
    url = "/api/web/runs/" + RUN_ID
    assert api.get(url).status_code == 200
    recovered = api.get(url).json()
    assert recovered["workflow_id"] == 987 and recovered["status"] == "failed"
    assert recovered["report_ready"]
