"""Tests for Colab LLM runtime URL updates, error classification, status probes, and auth."""
from __future__ import annotations

import dataclasses
import json
import socket
import ssl
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import config
import extractor
import main
import role_classifier as roles
from config import (
    get_active_llm_base_url,
    get_llm_base_url_source,
    normalize_llm_base_url,
    reset_runtime_llm_base_url,
    set_runtime_llm_base_url,
)
from extractor import (
    ExtractorError,
    call_local_llm,
    classify_llm_exception,
    classify_llm_http_status,
    probe_llm_status,
)
from template_engine import get_seed_template


@pytest.fixture
def api_client():
    main.app.dependency_overrides.clear()
    with TestClient(main.app) as client:
        yield client
    main.app.dependency_overrides.clear()


def _login_headers(client: TestClient, doctor_id: str = "BS_001") -> dict[str, str]:
    res = client.post("/api/auth/demo-login", json={"doctor_id": doctor_id})
    assert res.status_code == 200, res.text
    token = res.json()["token"]
    assert token
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. URL validation & /v1 normalization
# ---------------------------------------------------------------------------
class TestNormalizeLlmBaseUrl:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("https://demo-abc.trycloudflare.com", "https://demo-abc.trycloudflare.com/v1"),
            ("https://demo-abc.trycloudflare.com/", "https://demo-abc.trycloudflare.com/v1"),
            ("  https://demo-abc.trycloudflare.com/v1  ", "https://demo-abc.trycloudflare.com/v1"),
            ("https://DEMO-ABC.trycloudflare.com/v1/", "https://demo-abc.trycloudflare.com/v1"),
            ("https://demo-abc.trycloudflare.com/v1/models", "https://demo-abc.trycloudflare.com/v1"),
            (
                "https://demo-abc.trycloudflare.com/v1/chat/completions",
                "https://demo-abc.trycloudflare.com/v1",
            ),
            ("http://localhost:8080", "http://localhost:8080/v1"),
            ("http://127.0.0.1:8080/v1/", "http://127.0.0.1:8080/v1"),
            ("https://proxy.example.org/medgemma", "https://proxy.example.org/medgemma/v1"),
        ],
    )
    def test_valid_urls_are_normalized(self, raw, expected):
        assert normalize_llm_base_url(raw) == expected

    @pytest.mark.parametrize(
        "invalid",
        [
            "",
            "   ",
            "demo-abc.trycloudflare.com/v1",
            "ftp://demo-abc.trycloudflare.com/v1",
            "javascript:alert(1)",
            "file:///etc/passwd",
            "https://",
            "https://demo abc.trycloudflare.com/v1",
            "https://demo-abc.trycloudflare.com/v1?foo=bar",
            "https://demo-abc.trycloudflare.com/v1#frag",
            "https://user:pass@demo-abc.trycloudflare.com/v1",
            "http://localhost:99999/v1",
        ],
    )
    def test_invalid_urls_are_rejected(self, invalid):
        with pytest.raises(ValueError):
            normalize_llm_base_url(invalid)


# ---------------------------------------------------------------------------
# 2. Runtime persistence & .env fallback
# ---------------------------------------------------------------------------
class TestRuntimePersistence:
    def test_persists_runtime_url_and_falls_back_when_deleted(self, tmp_path):
        runtime_file = tmp_path / "work" / "llm_runtime.json"
        assert get_llm_base_url_source(config_path=runtime_file) == "env"
        default_url = get_active_llm_base_url(config_path=runtime_file)

        saved = set_runtime_llm_base_url(
            "https://tunnel-one.trycloudflare.com",
            updated_by="BS_001",
            config_path=runtime_file,
        )
        assert saved == "https://tunnel-one.trycloudflare.com/v1"
        assert runtime_file.is_file()
        assert get_active_llm_base_url(config_path=runtime_file) == saved
        assert get_llm_base_url_source(config_path=runtime_file) == "runtime"

        # Simulate container restart / external deletion -> fallback to .env default
        runtime_file.unlink()
        assert get_active_llm_base_url(config_path=runtime_file) == default_url
        assert get_llm_base_url_source(config_path=runtime_file) == "env"

    def test_corrupt_runtime_file_falls_back_cleanly(self, tmp_path):
        runtime_file = tmp_path / "llm_runtime.json"
        runtime_file.write_text("{corrupt json", encoding="utf-8")
        assert get_llm_base_url_source(config_path=runtime_file) == "env"
        assert get_active_llm_base_url(config_path=runtime_file) == config.get_default_llm_base_url()

    def test_reset_deletes_runtime_file(self, tmp_path):
        runtime_file = tmp_path / "llm_runtime.json"
        set_runtime_llm_base_url("http://localhost:9001", config_path=runtime_file)
        assert runtime_file.is_file()
        reset_url = reset_runtime_llm_base_url(config_path=runtime_file)
        assert not runtime_file.exists()
        assert reset_url == config.get_default_llm_base_url()


# ---------------------------------------------------------------------------
# 3. Standardized LLM connection error mapping
# ---------------------------------------------------------------------------
class TestLlmErrorMapping:
    def test_maps_dns_error(self):
        cause = socket.gaierror(-2, "Name or service not known")
        err = httpx.ConnectError("[Errno -2] Name or service not known")
        err.__cause__ = cause
        info = classify_llm_exception(err)
        assert info.error_code == "LLM_DNS_ERROR"
        assert "colab_medgemma.ipynb" in info.message
        assert "Cài đặt" in info.message

    def test_maps_timeout_error(self):
        info = classify_llm_exception(httpx.ReadTimeout("timed out"))
        assert info.error_code == "LLM_TIMEOUT"
        assert "quá thời gian chờ" in info.message

    def test_maps_ssl_error(self):
        err = httpx.ConnectError("TLS handshake failed")
        err.__cause__ = ssl.SSLError("CERTIFICATE_VERIFY_FAILED")
        info = classify_llm_exception(err)
        assert info.error_code == "LLM_SSL_ERROR"
        assert "SSL/TLS" in info.message

    @pytest.mark.parametrize(
        ("status_code", "expected_code"),
        [
            (502, "LLM_BAD_GATEWAY"),
            (503, "LLM_SERVICE_UNAVAILABLE"),
            (504, "LLM_GATEWAY_TIMEOUT"),
            (530, "LLM_TUNNEL_OFFLINE"),
        ],
    )
    def test_maps_cloudflare_http_status_codes(self, status_code, expected_code):
        request = httpx.Request("POST", "https://dead.trycloudflare.com/v1/chat/completions")
        response = httpx.Response(status_code, request=request)
        exc = httpx.HTTPStatusError(f"HTTP {status_code}", request=request, response=response)
        info = classify_llm_exception(exc)
        assert info.error_code == expected_code
        assert str(status_code) in info.message
        assert classify_llm_http_status(status_code).error_code == expected_code

    def test_extract_endpoint_returns_502_with_error_code_and_no_traceback(self, api_client, monkeypatch):
        monkeypatch.setattr(
            extractor,
            "settings",
            dataclasses.replace(
                extractor.settings,
                llm_mode="local",
                allow_remote_llm=True,
                llm_base_url="https://expired-link.trycloudflare.com/v1",
            ),
        )

        class FailingClient:
            def __init__(self, timeout=None):
                self.timeout = timeout

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def post(self, url, json=None, headers=None):
                req = httpx.Request("POST", url)
                res = httpx.Response(530, request=req)
                raise httpx.HTTPStatusError("Cloudflare 530", request=req, response=res)

        monkeypatch.setattr(extractor.httpx, "Client", FailingClient)
        response = api_client.post(
            "/api/extract",
            json={
                "template_id": "BA_01_NOI_KHOA",
                "utterances": [
                    {
                        "utterance_id": "utt_01",
                        "speaker": "BN",
                        "start_time": 0.0,
                        "end_time": 2.0,
                        "text": "Tôi bị đau đầu hai ngày nay.",
                    }
                ],
            },
        )
        assert response.status_code == 502
        body = response.json()
        assert body["error_code"] == "LLM_TUNNEL_OFFLINE"
        assert "530" in body["detail"]
        assert "colab_medgemma.ipynb" in body["detail"]
        assert "Traceback" not in body["detail"]


# ---------------------------------------------------------------------------
# 4. GET /api/llm/status
# ---------------------------------------------------------------------------
class TestLlmStatusEndpoint:
    def test_status_connected_and_does_not_leak_api_key(self, api_client, monkeypatch):
        secret_key = "super-secret-demo-api-key-999"
        monkeypatch.setattr(
            extractor,
            "settings",
            dataclasses.replace(
                extractor.settings,
                llm_api_key=secret_key,
                llm_base_url="http://localhost:8080/v1",
            ),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            assert str(request.url) == "http://localhost:8080/v1/models"
            assert request.headers["Authorization"] == f"Bearer {secret_key}"
            return httpx.Response(200, json={"data": [{"id": "medgemma-4b-it"}]})

        real_client = httpx.Client
        monkeypatch.setattr(
            extractor.httpx,
            "Client",
            lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
        )

        response = api_client.get("/api/llm/status")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["connected"] is True
        assert body["base_url"] == "http://localhost:8080/v1"
        assert isinstance(body["latency_ms"], int)
        assert body["error_code"] is None
        assert "Đã kết nối" in body["message"]
        assert secret_key not in json.dumps(body)

    @pytest.mark.parametrize(
        ("exc_or_status", "expected_code"),
        [
            (httpx.ConnectError("[Errno -2] Name or service not known"), "LLM_DNS_ERROR"),
            (httpx.ConnectTimeout("timed out"), "LLM_TIMEOUT"),
            (502, "LLM_BAD_GATEWAY"),
            (503, "LLM_SERVICE_UNAVAILABLE"),
            (504, "LLM_GATEWAY_TIMEOUT"),
            (530, "LLM_TUNNEL_OFFLINE"),
        ],
    )
    def test_status_disconnected_maps_errors(self, api_client, monkeypatch, exc_or_status, expected_code):
        monkeypatch.setattr(
            extractor,
            "settings",
            dataclasses.replace(
                extractor.settings,
                allow_remote_llm=True,
                llm_base_url="https://dead-tunnel.trycloudflare.com/v1",
            ),
        )

        def handler(request: httpx.Request) -> httpx.Response:
            if isinstance(exc_or_status, int):
                return httpx.Response(exc_or_status, request=request)
            raise exc_or_status

        real_client = httpx.Client
        monkeypatch.setattr(
            extractor.httpx,
            "Client",
            lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
        )

        response = api_client.get("/api/llm/status")
        assert response.status_code == 200
        body = response.json()
        assert body["connected"] is False
        assert body["base_url"] == "https://dead-tunnel.trycloudflare.com/v1"
        assert body["error_code"] == expected_code
        assert body["message"]

    def test_status_preview_url_requires_doctor_auth(self, api_client):
        res = api_client.get("/api/llm/status", params={"url": "http://localhost:8080/v1"})
        assert res.status_code == 401


# ---------------------------------------------------------------------------
# 5. PUT /api/llm/config (auth, validation, runtime effect on MedGemma & role_classifier)
# ---------------------------------------------------------------------------
class TestLlmConfigEndpoint:
    def test_put_config_requires_valid_doctor_session(self, api_client):
        # Missing auth
        res = api_client.put("/api/llm/config", json={"base_url": "http://localhost:8081/v1"})
        assert res.status_code == 401

        # Forged token
        res = api_client.put(
            "/api/llm/config",
            json={"base_url": "http://localhost:8081/v1"},
            headers={"Authorization": "Bearer forged-token"},
        )
        assert res.status_code == 401

        # Logged-out token
        headers = _login_headers(api_client)
        assert api_client.post("/api/auth/logout", headers=headers).status_code == 200
        res = api_client.put(
            "/api/llm/config",
            json={"base_url": "http://localhost:8081/v1"},
            headers=headers,
        )
        assert res.status_code == 401

    def test_put_config_rejects_invalid_url_and_disallowed_remote(self, api_client, monkeypatch):
        headers = _login_headers(api_client)

        bad = api_client.put("/api/llm/config", json={"base_url": "ftp://invalid.host"}, headers=headers)
        assert bad.status_code == 422

        monkeypatch.setattr(main, "settings", dataclasses.replace(main.settings, allow_remote_llm=False))
        remote = api_client.put(
            "/api/llm/config",
            json={"base_url": "https://colab-demo.trycloudflare.com/v1"},
            headers=headers,
        )
        assert remote.status_code == 400
        assert "ALLOW_REMOTE_LLM" in remote.json()["detail"]

    def test_put_config_applies_immediately_to_medgemma_and_role_classifier_and_can_reset(
        self, api_client, monkeypatch
    ):
        for mod in (config, extractor, main, roles):
            monkeypatch.setattr(
                mod,
                "settings",
                dataclasses.replace(
                    mod.settings,
                    allow_remote_llm=True,
                    role_llm_enabled=True,
                    role_llm_base_url="",
                ),
            )

        headers = _login_headers(api_client, doctor_id="BS_DEMO")
        update_res = api_client.put(
            "/api/llm/config",
            json={"base_url": "  https://fresh-colab.trycloudflare.com/  "},
            headers=headers,
        )
        assert update_res.status_code == 200, update_res.text
        updated_body = update_res.json()
        assert updated_body["status"] == "updated"
        assert updated_body["base_url"] == "https://fresh-colab.trycloudflare.com/v1"
        assert updated_body["source"] == "runtime"

        # 1) Verify MedGemma call_local_llm immediately uses the new runtime URL
        seen_urls = []

        def llm_handler(request: httpx.Request) -> httpx.Response:
            seen_urls.append(str(request.url))
            if str(request.url).endswith("/models"):
                return httpx.Response(200, json={"data": [{"id": "medgemma-4b-it"}]})
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"SPEAKER_00":"BN","SPEAKER_01":"BS"}'}}]},
            )

        real_client = httpx.Client
        monkeypatch.setattr(
            extractor.httpx,
            "Client",
            lambda **kw: real_client(transport=httpx.MockTransport(llm_handler), **kw),
        )
        monkeypatch.setattr(
            roles.httpx,
            "Client",
            lambda **kw: real_client(transport=httpx.MockTransport(llm_handler), **kw),
        )

        # MedGemma call
        content = call_local_llm("sys", "usr")
        assert "SPEAKER_00" in content
        assert seen_urls[-1] == "https://fresh-colab.trycloudflare.com/v1/chat/completions"

        # role_classifier call (when ROLE_LLM_BASE_URL is empty -> inherits runtime URL!)
        utterances = [
            {"speaker": "SPEAKER_00", "start": 0.0, "end": 1.0, "text": "Tôi bị đau đầu."},
            {"speaker": "SPEAKER_01", "start": 1.5, "end": 2.5, "text": "Anh có sốt không?"},
        ]
        mapping = roles.classify_roles(utterances)
        assert mapping == {"SPEAKER_00": "BN", "SPEAKER_01": "BS"}
        assert seen_urls[-1] == "https://fresh-colab.trycloudflare.com/v1/chat/completions"

        # GET /api/llm/status also reflects the updated runtime URL
        status_res = api_client.get("/api/llm/status")
        assert status_res.status_code == 200
        assert status_res.json()["connected"] is True
        assert status_res.json()["base_url"] == "https://fresh-colab.trycloudflare.com/v1"
        assert status_res.json()["source"] == "runtime"

        # 2) If ROLE_LLM_BASE_URL IS configured separately, role_classifier honors it
        monkeypatch.setattr(
            roles,
            "settings",
            dataclasses.replace(roles.settings, role_llm_base_url="http://localhost:9099"),
        )
        roles.classify_roles(utterances)
        assert seen_urls[-1] == "http://localhost:9099/v1/chat/completions"

        # 3) Reset back to .env default via DELETE /api/llm/config
        reset_res = api_client.delete("/api/llm/config", headers=headers)
        assert reset_res.status_code == 200, reset_res.text
        assert reset_res.json()["status"] == "reset"
        assert reset_res.json()["source"] == "env"
        assert reset_res.json()["base_url"] == config.get_default_llm_base_url(main.settings)
