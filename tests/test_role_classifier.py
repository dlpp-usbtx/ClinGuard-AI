"""Role classification contract, request budget, fallback, and API integration."""
import dataclasses
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import asr
import main
import role_classifier as roles


@pytest.fixture
def dialogue():
    return [{"speaker": "SPEAKER_00", "start": 1.25, "end": 2.5, "text": "Tôi bị đau bụng từ hôm qua."},
            {"speaker": "SPEAKER_00", "start": 4.0, "end": 5.1, "text": "Dạ, tôi không dùng thuốc."},
            {"speaker": "SPEAKER_01", "start": 6.0, "end": 7.0, "text": "Anh có sốt không? Tôi cần kiểm tra thêm."}]


@pytest.mark.parametrize("content", [
    '{"SPEAKER_00":"BN","SPEAKER_01":"BS"}',
    '<think>internal {"ignore":true}</think> {"SPEAKER_00":"BN","SPEAKER_01":"BS"}',
    '<THINK>reason\nreason</THINK>```json\n{"SPEAKER_00":"BN","SPEAKER_01":"BS"}\n```',
    'prefilled reasoning</think> {"SPEAKER_00":"BN","SPEAKER_01":"BS"}',
])
def test_clean_mapping(content):
    assert roles.parse_mapping(content) == {"SPEAKER_00": "BN", "SPEAKER_01": "BS"}


@pytest.mark.parametrize("content", [
    '{}', '[]', 'null', 'not json',
    '{"SPEAKER_00":"BS","SPEAKER_01":"BS"}',
    '{"SPEAKER_00":"BS","SPEAKER_01":"BN","extra":"BS"}',
    '{"SPEAKER_00":"doctor","SPEAKER_01":"BN"}',
    '{"SPEAKER_00":"BS","SPEAKER_00":"BS","SPEAKER_01":"BN"}',
    '<think>unclosed {"SPEAKER_00":"BS","SPEAKER_01":"BN"}',
    None,
])
def test_invalid_mapping(content):
    with pytest.raises((ValueError, TypeError)):
        roles.parse_mapping(content)


@pytest.mark.parametrize("enabled", [True, False])
def test_fallback_aggregates_identity_not_turns(monkeypatch, dialogue, enabled):
    monkeypatch.setattr(roles, "settings", dataclasses.replace(roles.settings, role_llm_enabled=enabled))
    calls = []
    def timeout(us):
        calls.append(us)
        raise httpx.ReadTimeout("offline")
    monkeypatch.setattr(roles, "request_role_llm", timeout)
    assert roles.classify_roles(dialogue) == {"SPEAKER_00": "BN", "SPEAKER_01": "BS"}
    assert len(calls) == int(enabled)


def test_one_request_contains_entire_conversation(monkeypatch, dialogue):
    calls = []
    def handler(request):
        calls.append(request)
        payload = json.loads(request.content)
        assert json.loads(payload["messages"][1]["content"]) == [
            {"speaker": u["speaker"], "text": u["text"]} for u in dialogue]
        assert payload["model"] == "fine-tuned-role"
        assert request.url == "http://localhost:9090/v1/chat/completions"
        return httpx.Response(200, json={"choices": [{"message": {"content":
            '<think>analysis</think>{"SPEAKER_00":"BN","SPEAKER_01":"BS"}'}}]})
    real_client = httpx.Client
    monkeypatch.setattr(roles.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(roles, "settings", dataclasses.replace(roles.settings, role_llm_enabled=True,
        role_llm_base_url="http://localhost:9090", role_llm_model="fine-tuned-role"))
    result = roles.label_utterances(dialogue)
    assert [u.speaker for u in result] == ["BN", "BN", "BS"]
    assert result[0].start_time == 1.25 and result[1].end_time == 5.1
    assert len(calls) == 1


@pytest.mark.parametrize("failure", ["status", "bad_envelope", "bad_mapping"])
def test_http_failures_never_retry(monkeypatch, dialogue, failure):
    calls = []
    def handler(request):
        calls.append(request)
        if failure == "status":
            return httpx.Response(503)
        if failure == "bad_envelope":
            return httpx.Response(200, json={})
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
    real_client = httpx.Client
    monkeypatch.setattr(roles.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(roles, "settings", dataclasses.replace(roles.settings, role_llm_enabled=True,
        role_llm_base_url="http://localhost:9090/v1"))
    assert roles.classify_roles(dialogue)["SPEAKER_00"] == "BN"
    assert len(calls) == 1


def test_single_voice_and_empty(monkeypatch, dialogue):
    monkeypatch.setattr(roles, "settings", dataclasses.replace(roles.settings, role_llm_enabled=False))
    assert roles.classify_roles(dialogue[:2]) == {"SPEAKER_00": "BN"}
    assert roles.classify_roles([]) == {}


def test_remote_endpoint_is_not_called(monkeypatch, dialogue):
    monkeypatch.setattr(roles, "settings", dataclasses.replace(roles.settings,
        role_llm_enabled=True, role_llm_base_url="https://public.example/v1", allow_remote_llm=False))
    monkeypatch.setattr(roles, "is_local_endpoint", lambda url: False)
    monkeypatch.setattr(roles.httpx, "Client", lambda **kw: pytest.fail("Must not create remote client"))
    assert roles.classify_roles(dialogue)["SPEAKER_00"] == "BN"


def test_transcribe_api_returns_legacy_schema(monkeypatch, dialogue):
    monkeypatch.setattr(asr, "settings", dataclasses.replace(asr.settings, asr_mode="local"))
    monkeypatch.setattr(asr, "_load_model", lambda: object())
    monkeypatch.setattr(asr, "_transcribe_with_vad", lambda *args: dialogue)
    monkeypatch.setattr(roles, "settings", dataclasses.replace(roles.settings, role_llm_enabled=False))
    with TestClient(main.app) as client:
        result = client.post("/api/transcribe", files={"file": ("test.wav", b"RIFF1234WAVEdata", "audio/wav")})
    assert result.status_code == 200
    assert [u["speaker"] for u in result.json()] == ["BN", "BN", "BS"]
    assert set(result.json()[0]) == {"utterance_id", "speaker", "start_time", "end_time", "text"}
