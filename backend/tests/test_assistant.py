import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from omnios import assistant


@pytest.fixture
def api(monkeypatch):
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
