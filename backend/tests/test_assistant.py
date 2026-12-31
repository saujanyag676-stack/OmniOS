import hashlib
import json
import time

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from omnios import assistant, local_model


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("OMNIOS_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("OMNIOS_LLM_API_KEY", raising=False)
    app = FastAPI()
    app.include_router(assistant.router)
    return TestClient(app)


def test_local_diagnosis_offline_and_redacted(api):
    response = api.post("/assistant/analyze", json={"log": "FileNotFoundError: asset Logo.png (TOKEN=super-secret)"})
    assert response.status_code == 200
    diagnosis = response.json()
    assert diagnosis["source"] == "local" and diagnosis["tests"]
    assert "path" in diagnosis["findings"][0]["cause"]
    assert "super-secret" not in response.text
    assert api.get("/assistant/status").json()["llm_configured"] is False
    assert api.post("/assistant/analyze", json={"log": "trace", "use_llm": True}).status_code == 409
    assert api.post("/assistant/analyze", json={"log": "  "}).status_code == 422


def test_run_summary_compares_observed_status(api, monkeypatch):
    monkeypatch.setattr(assistant, "get_run", lambda _id: {
        "project":"pkg", "preset":"python", "results":[
            {"name":"Jammy", "os":"Linux", "status":"passed", "log":"1 passed", "error":""},
            {"name":"Alpine", "os":"Linux", "status":"failed","log":"ImportError: no such module", "error":""}]})
    res = api.post("/assistant/analyze", json={"run_id":"r"}).json()
    assert "Jammy (Linux): passed" in res["summary"] and "Alpine (Linux): failed" in res["summary"]
    assert res["findings"][0]["evidence"] == "ImportError: no such module"


def test_local_model_uses_redacted_log_without_cloud_credentials(api, monkeypatch):
    def generate(log, schema):
        assert "private-password" not in log and "[redacted]" in log
        assert "ModuleNotFoundError" in log
        return json.dumps({"summary": "Missing dependency", "findings": [], "tests": ["Check dependencies"]})

    monkeypatch.setattr(local_model, "generate", generate)
    request = {"log": "ModuleNotFoundError: example password=private-password", "use_local_model": True}
    result = api.post("/assistant/analyze", json=request)
    assert result.status_code == 200 and result.json()["source"] == "local_model"
    assert api.post("/assistant/analyze", json={**request, "use_llm": True}).status_code == 422
    monkeypatch.setattr(local_model, "generate", lambda *_: "invalid JSON")
    assert api.post("/assistant/analyze", json=request).status_code == 502


def test_local_model_rejects_bad_download_and_retries(api, monkeypatch):
    def asset(name, data):
        return "https://example.org/" + name, len(data), hashlib.sha256(data).hexdigest()

    monkeypatch.setattr(local_model, "runtime", lambda: asset("runtime", b"runtime"))
    monkeypatch.setattr(local_model, "MODEL", asset("model", b"model"))
    content = {"runtime": b"runtime", "model": b"wrong"}
    monkeypatch.setattr(httpx, "stream", lambda method, url, **kw: httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, content=content[req.url.path[1:]]))
    ).stream(method, url, **kw))

    def wait_for(state):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if api.get("/assistant/status").json()["local_model"]["state"] == state:
                return
            time.sleep(0.02)
        pytest.fail("Model download did not reach " + state)

    assert api.post("/assistant/analyze", json={"log": "error", "use_local_model": True}).status_code == 409
    assert api.post("/assistant/model").status_code == 202
    wait_for("failed")
    assert not local_model.directory().exists()
    content["model"] = b"model"
    assert api.post("/assistant/model").status_code == 202
    wait_for("ready")
    assert (local_model.directory() / "model.gguf").read_bytes() == b"model"


def provider_fixture(monkeypatch, callback):
    original = httpx.Client
    def fake_client(**kwargs):
        return original(transport=httpx.MockTransport(callback), **kwargs)
    monkeypatch.setattr(assistant.httpx, "Client", fake_client)
    monkeypatch.setenv("OMNIOS_LLM_API_KEY", "test-key")


def test_validates_structured_provider_reply(api, monkeypatch):
    def respond(request):
        assert request.url.host == "api.openai.com"
        assert request.headers["Authorization"] == "Bearer test-key"
        assert b"json_schema" in request.content and b"private-password" not in request.content
        return httpx.Response(200, json={"choices":[{"finish_reason":"stop","message":{
            "content":'{"summary":"Investigate the environment.","findings":[],"tests":["Run again."]}'}}]})
    provider_fixture(monkeypatch, respond)
    res = api.post("/assistant/analyze", json={"log":"password=private-password", "use_llm":True})
    assert res.status_code == 200 and res.json()["source"] == "llm"


@pytest.mark.parametrize("status,data,expected", [
    (200, {"choices":[]}, 502), (200, {"choices":[{"message":{"refusal":"declined"}}]},502),
    (401, {}, 502), (429, {}, 429)])
def test_provider_failures(api, monkeypatch, status, data, expected):
    provider_fixture(monkeypatch, lambda _: httpx.Response(status, json=data))
    res = api.post("/assistant/analyze", json={"log":"trace", "use_llm":True})
    assert res.status_code == expected and "test-key" not in res.text
